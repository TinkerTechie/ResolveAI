"""Only permit new, isolated customer identities."""

from alembic import op

revision = "005j"
down_revision = "005i"


def upgrade():
    op.execute("""CREATE FUNCTION public.register_customer(u text,d text,h text)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
    DECLARE b text := 'C-' || upper(replace(gen_random_uuid()::text,'-',''));
    BEGIN
      INSERT INTO public.accounts(username,desk,buyer,access_role,password_hash)
        VALUES(u,d,b,'customer',h) ON CONFLICT(username) DO NOTHING;
      IF NOT FOUND THEN RETURN false; END IF;
      INSERT INTO public.customers(id,desk,city,risk_score) VALUES(b,d,'Unknown',30);
      RETURN true;
    END $$""")
    op.execute(
        "REVOKE ALL ON FUNCTION public.register_customer(text,text,text) FROM PUBLIC"
    )


def downgrade():
    op.execute("DROP FUNCTION public.register_customer(text,text,text)")
