"""Store structured readings and human decisions for documentary controls."""
from alembic import op
import sqlalchemy as sa

from app.document_control_models import DocumentControlDecision, DocumentControlReading

revision = '0023'
down_revision = '0022'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    for model in (DocumentControlReading, DocumentControlDecision):
        model.__table__.create(conn, checkfirst=True)


def downgrade():
    conn = op.get_bind()
    for model in (DocumentControlDecision, DocumentControlReading):
        table = model.__table__
        if conn.scalar(sa.select(sa.literal(1)).select_from(table).limit(1)):
            raise RuntimeError('Retour arrière refusé : des lectures ou décisions seraient perdues.')
    for model in (DocumentControlDecision, DocumentControlReading):
        model.__table__.drop(conn, checkfirst=True)
