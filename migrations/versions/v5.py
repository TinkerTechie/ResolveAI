"""Group customer identities under the configured operations desk."""

from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.execute("""CREATE TABLE customers (
        id text PRIMARY KEY, desk text NOT NULL, city text NOT NULL,
        risk_score smallint NOT NULL CHECK(risk_score BETWEEN 0 AND 100),
        token_digest text UNIQUE, synthetic boolean NOT NULL DEFAULT false,
        CHECK(id<>desk), CHECK(token_digest IS NULL OR length(token_digest)=64))""")
    op.execute("CREATE INDEX customers_desk ON customers(desk,id)")
    op.execute("CREATE INDEX orders_buyer ON orders(owner_id)")
    op.execute("CREATE INDEX tickets_buyer_key ON tickets(request_key,owner_id)")
    op.execute("""CREATE FUNCTION enforce_profile_risk() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NEW.actor='auto' AND EXISTS(SELECT 1 FROM orders o JOIN customers b ON o.owner_id=b.id WHERE o.id=NEW.order_id AND b.risk_score>=30)
      THEN RAISE EXCEPTION 'customer risk requires review'; END IF;
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER profile_guard BEFORE INSERT ON ticket_actions FOR EACH ROW EXECUTE FUNCTION enforce_profile_risk()"
    )


def downgrade():
    raise RuntimeError(
        "Preserve identity mappings and review customer retention before rollback."
    )
