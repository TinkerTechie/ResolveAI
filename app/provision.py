"""Only invoked by the migration container with database owner credentials."""

import os, psycopg
from psycopg import sql

with psycopg.connect(os.environ["DATABASE_URL"].replace("+asyncpg", "")) as c:
    pw = os.environ["APP_PASSWORD"]
    if len(pw) < 32:
        raise ValueError("APP_PASSWORD too short")
    if not c.execute("SELECT 1 FROM pg_roles WHERE rolname='resolve_app'").fetchone():
        c.execute("CREATE ROLE resolve_app LOGIN")
    c.execute(sql.SQL("ALTER ROLE resolve_app PASSWORD {}").format(sql.Literal(pw)))
    c.execute("""
    GRANT USAGE ON SCHEMA public TO resolve_app;
    GRANT SELECT, INSERT ON merchant_imports TO resolve_app;
    GRANT INSERT(id,owner_id,amount,method,risk_score,delivered) ON orders TO resolve_app;
    GRANT UPDATE(display_name) ON customer_identity TO resolve_app;
    GRANT SELECT,INSERT,UPDATE(verified) ON customer_identity TO resolve_app;
    GRANT EXECUTE ON FUNCTION customer_password(text,text,bigint) TO resolve_app;
    GRANT EXECUTE ON FUNCTION public.register_customer(text,text,text) TO resolve_app;
    GRANT SELECT ON accounts,customers,orders,domain_profiles,tickets,policy_chunks,trusted_records,transactions,
        ticket_actions,audit_logs,review_claims,evidence_citations,decisions TO resolve_app;
    GRANT INSERT ON tickets,review_claims,evidence_citations,ticket_actions,transactions,decisions,audit_logs TO resolve_app;
    GRANT UPDATE(state,packet,attempts,retry_at) ON tickets TO resolve_app;
    GRANT UPDATE(resolved) ON orders TO resolve_app;
    GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO resolve_app;
    """)
