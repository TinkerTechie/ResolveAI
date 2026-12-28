from alembic import op

revision = "005k"
down_revision = "005j"


def upgrade():
    op.execute("""CREATE TABLE customer_identity(
      username text PRIMARY KEY REFERENCES accounts(username),
      email text UNIQUE NOT NULL, display_name text NOT NULL,
      google_sub text UNIQUE, verified boolean NOT NULL DEFAULT false)""")
    op.execute("""CREATE FUNCTION customer_password(u text,h text,v bigint) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
    BEGIN
      UPDATE public.accounts SET password_hash=h, version=version+1 WHERE username=u AND version=v AND access_role='customer' AND enabled AND EXISTS(SELECT FROM public.customer_identity WHERE username=u AND google_sub IS NULL);
      IF NOT FOUND THEN RAISE EXCEPTION 'invalid reset'; END IF;
      UPDATE public.customer_identity SET verified=true WHERE username=u;
    END $$""")
    op.execute("REVOKE ALL ON FUNCTION customer_password(text,text,bigint) FROM PUBLIC")


def downgrade():
    raise RuntimeError("Preserve customer identities")
