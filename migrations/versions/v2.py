from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute(
        "CREATE TABLE trusted_records(domain text REFERENCES domain_profiles, owner_id text, ref text, facts jsonb NOT NULL,PRIMARY KEY(domain,owner_id,ref))"
    )
    op.execute(
        "CREATE TABLE decisions(ticket_id uuid PRIMARY KEY REFERENCES tickets,reviewer text NOT NULL, decision_key text NOT NULL, approve boolean NOT NULL, note text NOT NULL, UNIQUE(reviewer,decision_key))"
    )
    op.execute(
        "CREATE TRIGGER immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON decisions FOR EACH STATEMENT EXECUTE FUNCTION immutable_record()"
    )


def downgrade():
    raise RuntimeError("Manual retention review required")
