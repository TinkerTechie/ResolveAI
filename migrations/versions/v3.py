from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.execute("""CREATE FUNCTION decision_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NEW.actor<>'auto' AND NOT EXISTS(SELECT 1 FROM decisions WHERE ticket_id=NEW.id AND approve AND 'reviewer:'||reviewer=NEW.actor AND note IN ('confirmed','exception'))
      THEN RAISE EXCEPTION 'review decision missing'; END IF;
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER approval BEFORE INSERT ON ticket_actions FOR EACH ROW EXECUTE FUNCTION decision_guard()"
    )
    op.execute("""CREATE FUNCTION citation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
     IF NOT EXISTS(SELECT 1 FROM evidence_citations WHERE claim_id=NEW.id)
     THEN RAISE EXCEPTION 'uncited claim'; END IF;
     RETURN NULL;
    END $$""")
    op.execute(
        "CREATE CONSTRAINT TRIGGER cited AFTER INSERT ON review_claims DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION citation_guard()"
    )


def downgrade():
    raise RuntimeError("Manual retention review required")
