"""Require a reviewer for all model-inferred remedies."""

from alembic import op

revision = "006"
down_revision = "005l"


def upgrade():
    op.execute("""CREATE FUNCTION require_human_prediction() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NEW.actor='auto' AND EXISTS(SELECT 1 FROM tickets WHERE id=NEW.id AND payload ? 'prediction')
      THEN RAISE EXCEPTION 'model predictions cannot authorize a remedy'; END IF;
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER prediction_guard BEFORE INSERT ON ticket_actions FOR EACH ROW EXECUTE FUNCTION require_human_prediction()"
    )


def downgrade():
    raise RuntimeError(
        "Do not remove the prediction guard while inferred tickets exist."
    )
