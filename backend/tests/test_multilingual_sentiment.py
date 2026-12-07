"""Tests for Telugu, Hindi, English, and mixed-language detection and bulk sentiment."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.db.models import Analysis, Comment, SentimentResult, User, Video, Workspace
from app.services.embedding_service import EmbeddingService, detect_language_code
from app.services.groq_service import GroqService
from app.services.youtube_service import compute_text_hash, normalize_comment_text
from app.worker.pipeline import AnalysisPipeline


def test_multilingual_script_and_mixed_language_detection():
    assert detect_language_code("ఈ ఫోన్ కెమెరా చాలా బాగుంది") == "te"
    assert detect_language_code("यह योजना किसानों के लिए बहुत अच्छी है") == "hi"
    assert detect_language_code("Battery life on this phone is impressive!") == "en"
    assert detect_language_code("ఈ phone battery super గా ఉంది") == "te-en"
    assert detect_language_code("यह camera quality amazing है") == "hi-en"


def test_multilingual_embeddings_dimension_validated():
    embedder = EmbeddingService()
    vecs = embedder.embed_texts([
        "ఈ ఫోన్ చాలా బాగుంది",
        "यह योजना अच्छी है",
        "Great product launch",
    ])
    assert len(vecs) == 3
    assert all(len(v) == 384 for v in vecs)

    # Lightweight multilingual n-gram embedder keeps Telugu/English query similarity higher on matching topic
    q = embedder.embed_query("ఫోన్ కెమెరా")
    match = embedder.embed_query("ఈ ఫోన్ కెమెరా చాలా బాగుంది")
    unrelated = embedder.embed_query("completely unrelated weather forecast")
    sim_match = sum(a * b for a, b in zip(q, match))
    sim_unrel = sum(a * b for a, b in zip(q, unrelated))
    assert sim_match > sim_unrel


def test_bulk_comment_dedup_and_reasoning_escalation(db_session):
    user = User(email="ml@example.com", full_name="ML Tester", hashed_password="x")
    db_session.add(user)
    db_session.flush()
    ws = Workspace(owner_id=user.id, name="WS", slug="ws-ml")
    db_session.add(ws)
    db_session.flush()
    analysis = Analysis(
        workspace_id=ws.id,
        created_by=user.id,
        title="Multilingual Test",
        domain_preset="product_intelligence",
        target_languages=["te", "hi", "en"],
        max_videos=10,
    )
    db_session.add(analysis)
    db_session.flush()
    video = Video(
        analysis_id=analysis.id,
        youtube_video_id="vid123",
        url="https://www.youtube.com/watch?v=vid123",
        title="Phone Launch Review",
    )
    db_session.add(video)
    db_session.flush()

    raw_comments = [
        ("c1", "ఈ ఫోన్ కెమెరా చాలా బాగుంది"),  # Telugu positive
        ("c2", "ఈ ఫోన్ కెమెరా చాలా బాగుంది"),  # Duplicate Telugu
        ("c3", "कीमत बहुत ज़्यादा है लेकिन फीचर्स अच्छे हैं"),  # Hindi mixed -> escalate
        ("c4", "Great display, worth buying!"),  # English positive
        ("c5", "ఈ price లో camera okay కానీ heating issue ఉంది"),  # Mixed te-en
    ]
    for cid, txt in raw_comments:
        norm = normalize_comment_text(txt)
        db_session.add(
            Comment(
                analysis_id=analysis.id,
                video_id=video.id,
                youtube_comment_id=cid,
                text_original=txt,
                text_normalized=norm,
                text_hash=compute_text_hash(norm),
                detected_language=detect_language_code(norm),
            )
        )
    db_session.commit()

    bulk_payload = {
        "results": [
            {
                "item_index": 0,
                "sentiment": "positive",
                "emotion": "admiration",
                "language": "te",
                "aspect": "camera",
                "target": "phone",
                "reason": "Praises camera in Telugu",
                "confidence": 0.94,
                "needs_reasoning_review": False,
            },
            {
                "item_index": 1,
                "sentiment": "mixed",
                "emotion": "ambivalence",
                "language": "hi",
                "aspect": "pricing",
                "target": "phone",
                "reason": "High price vs good features",
                "confidence": 0.55,
                "needs_reasoning_review": True,
            },
            {
                "item_index": 2,
                "sentiment": "positive",
                "emotion": "joy",
                "language": "en",
                "aspect": "display",
                "target": "phone",
                "reason": "Positive display feedback",
                "confidence": 0.91,
                "needs_reasoning_review": False,
            },
            {
                "item_index": 3,
                "sentiment": "mixed",
                "emotion": "concern",
                "language": "te-en",
                "aspect": "thermals",
                "target": "phone",
                "reason": "Mixed te-en praise and heating note",
                "confidence": 0.85,
                "needs_reasoning_review": False,
            },
        ]
    }
    escalation_payload = {
        "sentiment": "mixed",
        "emotion": "caution",
        "language": "hi",
        "aspect": "pricing",
        "target": "phone",
        "reason": "Clarified mixed Hindi sentiment: features praised, price criticized.",
        "confidence": 0.88,
    }

    mock_client = MagicMock()
    mock_client.api_key = "gsk_test"

    def _raw_resp(content_dict):
        raw = MagicMock()
        raw.status_code = 200
        raw.headers = {}
        raw.parse.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(content_dict)))],
            usage=SimpleNamespace(prompt_tokens=120, completion_tokens=80),
        )
        return raw

    mock_client.chat.completions.with_raw_response.create.side_effect = [
        _raw_resp(bulk_payload),
        _raw_resp(escalation_payload),
    ]

    pipeline = AnalysisPipeline(groq_service=GroqService(client=mock_client))
    pipeline._classify_comments_in_batches(db_session, analysis)

    sentiments = db_session.query(SentimentResult).all()
    assert len(sentiments) == 5  # All 5 comments classified, c2 inherited from c1!
    escalated = [s for s in sentiments if s.escalated_to_reasoning]
    assert len(escalated) == 1
    assert escalated[0].model_used == "openai/gpt-oss-120b"
