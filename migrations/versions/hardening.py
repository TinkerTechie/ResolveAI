"""Persist worker leases separately from broker deliveries."""

from alembic import op

revision = "005h"
down_revision = "005"


def upgrade():
    op.execute(
        "ALTER TABLE tickets ADD attempts integer NOT NULL DEFAULT 0 CHECK(attempts>=0), ADD retry_at timestamptz"
    )
    op.execute("CREATE INDEX queued_due ON tickets(created_at) WHERE state='queued'")


def downgrade():
    op.execute("DROP INDEX queued_due")
    op.execute("ALTER TABLE tickets DROP attempts, DROP retry_at")
