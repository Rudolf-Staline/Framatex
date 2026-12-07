"""Add optional administrator MFA and recovery records."""
from alembic import op
revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

def upgrade():
    from app.admin_mfa_models import AdminMFA
    AdminMFA.__table__.create(op.get_bind(), checkfirst=True)

def downgrade():
    raise RuntimeError("MFA rollback requires an authorized backup restoration; refusing to remove second factors.")
