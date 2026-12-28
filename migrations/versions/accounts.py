"""Named accounts with immediate revocation via version checks."""

from alembic import op

revision = "005i"
down_revision = "005h"


def upgrade():
    op.execute("""CREATE TABLE accounts(
        username text PRIMARY KEY, desk text NOT NULL, buyer text,
        access_role text NOT NULL CHECK(access_role IN ('customer','agent','manager','admin')),
        password_hash text NOT NULL, enabled boolean NOT NULL DEFAULT true,
        version bigint NOT NULL DEFAULT 1,
        CHECK((access_role='customer')=(buyer IS NOT NULL)))""")


def downgrade():
    raise RuntimeError("Preserve existing accounts before rollback")
