from alembic import op

revision = "005l"
down_revision = "005k"


def upgrade():
    op.execute("""CREATE TABLE merchant_imports(
      order_id text PRIMARY KEY REFERENCES orders(id), product text NOT NULL,
      imported_by text NOT NULL, imported_at timestamptz NOT NULL DEFAULT now())""")
    op.execute("CREATE INDEX customer_history ON tickets(owner_id,created_at DESC)")


def downgrade():
    raise RuntimeError("Preserve merchant import records")
