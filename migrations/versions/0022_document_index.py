"""Queue and source passages for local document extraction and retrieval."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "document_index_jobs",
        sa.Column("version_id", sa.String(36), sa.ForeignKey("document_versions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("lease", sa.String(32)),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("analysis", sa.JSON()),
    )
    op.create_index("ix_document_index_jobs_available", "document_index_jobs", ["available_at"])
    op.create_table(
        "document_passages",
        sa.Column("version_id", sa.String(36), sa.ForeignKey("document_versions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("location", sa.JSON(), nullable=False),
        sa.Column("embedding", ARRAY(sa.REAL())),
        sa.Column("embedding_model", sa.String(160)),
    )
    op.execute("INSERT INTO document_index_jobs (version_id) SELECT id FROM document_versions")


def downgrade():
    op.drop_table("document_passages")
    op.drop_table("document_index_jobs")
