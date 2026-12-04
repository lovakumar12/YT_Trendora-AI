"""Grounded RAG Intelligence Chat endpoints powered exclusively by GroqCloud + pgvector."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_analysis
from app.db.models import Analysis, ChatMessage, User
from app.db.session import get_db
from app.schemas.analytics import ChatMessageOut, ChatRequest, ChatResponse
from app.services.groq_service import GroqServiceError
from app.services.rag_service import RagService

router = APIRouter(prefix="/api/v1/analyses/{analysis_id}/chat", tags=["chat"])


@router.get("", response_model=list[ChatMessageOut])
def list_chat_history(
    analysis: Analysis = Depends(get_owned_analysis),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.analysis_id == analysis.id)
        .order_by(ChatMessage.created_at.asc())
    ).all()
    return [ChatMessageOut.model_validate(r) for r in rows]


@router.post("", response_model=ChatResponse)
def ask_rag_chat(
    payload: ChatRequest,
    analysis: Analysis = Depends(get_owned_analysis),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rag = RagService()
    try:
        return rag.answer_question(
            db=db,
            analysis=analysis,
            user_id=current_user.id,
            question=payload.question,
        )
    except GroqServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Groq AI inference failed: {exc}",
        ) from exc
