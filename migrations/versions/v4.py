from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute(
        "ALTER TABLE policy_chunks ADD COLUMN encoder text NOT NULL DEFAULT 'concept-v1'"
    )
    op.execute("CREATE INDEX queue_idx ON tickets(state,created_at)")
    op.execute("CREATE INDEX history_idx ON tickets(owner_id,created_at)")
    op.execute("CREATE INDEX trace_idx ON audit_logs(ticket_id,id)")
    op.execute("""CREATE FUNCTION prevent_repeat() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE t tickets;
    BEGIN
      IF NEW.actor='auto' THEN
        SELECT * INTO t FROM tickets WHERE id=NEW.id;
        IF t.payload ? 'object' OR (SELECT count(DISTINCT order_id) FROM tickets WHERE owner_id=t.owner_id AND created_at>=now()-interval '30 days')>2
        THEN RAISE EXCEPTION 'repeat or media claim requires review'; END IF;
      END IF;
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER repeat_guard BEFORE INSERT ON ticket_actions FOR EACH ROW EXECUTE FUNCTION prevent_repeat()"
    )


def downgrade():
    raise RuntimeError("Manual retention review required")
