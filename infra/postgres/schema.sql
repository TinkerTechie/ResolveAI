CREATE TABLE domain_profiles(domain text PRIMARY KEY,allow_auto_action boolean NOT NULL CHECK (domain='commerce' OR NOT allow_auto_action));
INSERT INTO domain_profiles VALUES ('commerce',true),('medical',false),('engineering',false),('civic',false);
CREATE TABLE orders(
 id text PRIMARY KEY,owner_id text NOT NULL,amount numeric(12,2) NOT NULL CHECK(amount>0 AND amount<'Infinity'),
 method text NOT NULL CHECK(method IN ('COD','UPI')),risk_score int NOT NULL CHECK(risk_score BETWEEN 0 AND 100),
 delivered date NOT NULL,confirmed_issue text, resolved boolean NOT NULL DEFAULT false);
CREATE TABLE tickets(
 id uuid PRIMARY KEY,owner_id text NOT NULL,request_key text NOT NULL, fingerprint text NOT NULL,
 domain text NOT NULL REFERENCES domain_profiles, order_id text REFERENCES orders,
 payload jsonb NOT NULL, packet jsonb,state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','review','closed','rejected','blocked')),
 created_at timestamptz DEFAULT now(), UNIQUE(owner_id,request_key),
 CHECK((domain='commerce')=(order_id IS NOT NULL)));
CREATE TABLE policy_chunks(id text PRIMARY KEY,domain text NOT NULL REFERENCES domain_profiles,body text NOT NULL,embedding vector(384) NOT NULL,
 terms tsvector GENERATED ALWAYS AS(to_tsvector('simple',body)) STORED);
CREATE INDEX terms_idx ON policy_chunks USING gin(terms);
CREATE INDEX fuzzy_idx ON policy_chunks USING gin(body gin_trgm_ops);
CREATE TABLE review_claims(id bigserial PRIMARY KEY,ticket_id uuid NOT NULL REFERENCES tickets,claim text NOT NULL,
 verification_status text NOT NULL CHECK(verification_status IN ('verified','partially_matched','contradicted','unverified')));
CREATE TABLE evidence_citations(claim_id bigint REFERENCES review_claims,source_id text NOT NULL,excerpt text NOT NULL,PRIMARY KEY(claim_id,source_id));
CREATE TABLE ticket_actions(
 id uuid PRIMARY KEY REFERENCES tickets,order_id text UNIQUE NOT NULL REFERENCES orders,kind text NOT NULL CHECK(kind IN ('refund','replacement')),
 amount numeric(12,2) NOT NULL CHECK(amount>0 AND amount<'Infinity'),actor text NOT NULL,
 CHECK(actor<>'auto' OR amount<=2000),created_at timestamptz DEFAULT now());
CREATE TABLE transactions(
 action_id uuid REFERENCES ticket_actions,account text CHECK(account IN ('returns','customer_payable')),
 signed_amount numeric(12,2) NOT NULL CHECK(signed_amount<>0 AND signed_amount BETWEEN -9999999999.99 AND 9999999999.99),
 PRIMARY KEY(action_id,account));
CREATE TABLE audit_logs(id bigserial PRIMARY KEY,ticket_id uuid REFERENCES tickets, event text NOT NULL,
 sql_digests jsonb NOT NULL, retrieved_chunks jsonb NOT NULL,cache text NOT NULL,latency_ms int NOT NULL,
 actor text NOT NULL,created_at timestamptz DEFAULT clock_timestamp());
CREATE FUNCTION immutable_record() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'append only'; END $$;
DO $$ DECLARE tab text; BEGIN FOREACH tab IN ARRAY ARRAY['transactions','ticket_actions','audit_logs','review_claims','evidence_citations'] LOOP
 EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON %I FOR EACH STATEMENT EXECUTE FUNCTION immutable_record()',tab);
END LOOP; END $$;
CREATE FUNCTION validate_action() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE o orders; t tickets;
BEGIN
 SELECT * INTO STRICT t FROM tickets WHERE id=NEW.id FOR UPDATE;
 SELECT * INTO STRICT o FROM orders WHERE id=NEW.order_id FOR UPDATE;
 IF t.domain<>'commerce' OR t.order_id IS DISTINCT FROM o.id OR t.owner_id<>o.owner_id OR o.resolved OR NEW.amount<>o.amount
 OR NEW.kind IS DISTINCT FROM t.payload->>'action' OR (NEW.kind='refund' AND o.method<>'UPI')
 OR NOT (SELECT allow_auto_action FROM domain_profiles WHERE domain=t.domain)
 THEN RAISE EXCEPTION 'invalid settlement'; END IF;
 IF NEW.actor='auto' THEN
 PERFORM pg_advisory_xact_lock(hashtextextended(o.owner_id,0));
 IF t.state<>'queued' OR o.risk_score>=30 OR current_date-o.delivered NOT BETWEEN 0 AND 7
 OR o.confirmed_issue IS NULL OR o.confirmed_issue IS DISTINCT FROM t.payload->>'issue'
 OR o.method IS DISTINCT FROM t.payload->>'method' OR t.packet->>'eligible' IS DISTINCT FROM 'true'
 OR NOT EXISTS(SELECT 1 FROM review_claims c JOIN evidence_citations e ON c.id=e.claim_id JOIN policy_chunks p ON p.id=e.source_id
 WHERE c.ticket_id=t.id AND c.verification_status='verified' AND p.domain='commerce' AND p.id='commerce-v1' AND e.excerpt=p.body)
 OR EXISTS(SELECT 1 FROM ticket_actions a JOIN orders other ON other.id=a.order_id WHERE other.owner_id=o.owner_id AND a.created_at>now()-interval '30 days')
 THEN RAISE EXCEPTION 'automation blocked'; END IF;
 ELSIF t.state<>'review' OR NEW.actor NOT LIKE 'reviewer:%' THEN RAISE EXCEPTION 'invalid review'; END IF;
 UPDATE orders SET resolved=true WHERE id=o.id;
 RETURN NEW;
END $$;
CREATE TRIGGER guard BEFORE INSERT ON ticket_actions FOR EACH ROW EXECUTE FUNCTION validate_action();
CREATE FUNCTION balance_check() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a ticket_actions;
BEGIN
 IF TG_TABLE_NAME='transactions' THEN SELECT * INTO a FROM ticket_actions WHERE id=NEW.action_id; ELSE a:=NEW; END IF;
 IF (SELECT count(*) FROM transactions WHERE action_id=a.id)<>(CASE WHEN a.kind='refund' THEN 2 ELSE 0 END)
 OR EXISTS(SELECT 1 FROM transactions WHERE action_id=a.id AND signed_amount<>CASE WHEN account='returns' THEN a.amount ELSE -a.amount END)
 THEN RAISE EXCEPTION 'unbalanced journal'; END IF;
 RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER balanced AFTER INSERT ON ticket_actions DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION balance_check();
CREATE CONSTRAINT TRIGGER balanced AFTER INSERT ON transactions DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION balance_check();
