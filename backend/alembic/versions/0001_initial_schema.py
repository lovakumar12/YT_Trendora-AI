"""Initial YouTube Insight AI schema with pgvector extension.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from app.db.base import Base
from app.db import models  # noqa: F401

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    Base.metadata.create_all(bind=bind)

    if bind.dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_comments_embedding_hnsw "
            "ON comments USING hnsw (embedding vector_cosine_ops);"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_transcript_segments_embedding_hnsw "
            "ON transcript_segments USING hnsw (embedding vector_cosine_ops);"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_video_summaries_embedding_hnsw "
            "ON video_summaries USING hnsw (embedding vector_cosine_ops);"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_video_summaries_embedding_hnsw;")
        op.execute("DROP INDEX IF EXISTS ix_transcript_segments_embedding_hnsw;")
        op.execute("DROP INDEX IF EXISTS ix_comments_embedding_hnsw;")
    Base.metadata.drop_all(bind=bind)
