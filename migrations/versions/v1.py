from alembic import op
from pathlib import Path

revision = "001"
down_revision = None


def upgrade():
    op.get_bind().connection.driver_connection.execute(
        Path("infra/postgres/schema.sql").read_text()
    )


def downgrade():
    raise RuntimeError(
        "Restore an approved backup. Ledger history cannot be dropped automatically."
    )
