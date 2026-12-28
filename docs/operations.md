# Phase 5 • Multi-customer operations

Use a local sandbox with fake orders. From the ResolveAI root with your existing .env, run:

```sh
docker compose up -d --build
docker compose run --rm --build verify python -m app.customers --seed-synthetic
docker compose run -T --rm --no-deps verify python -m app.customers --csv > phase5-complaints.csv
wc -l phase5-complaints.csv
```

Expect 1,001 lines including the header. The privileged verify container is used only for provisioning and testing. Never send tokens in a CSV. Do not delete volumes or reset .env. Migration 005 adds customer profiles and a database risk guard. Old orders stay under the primary account. Re-seeding preserves delivery dates, tokens and resolutions.

## Review a batch

1. Hard-refresh http://localhost:8080. Enter ADMIN_TOKEN in the reviewer panel and load the dashboard.
2. Choose phase5-complaints.csv. Validate first. No tickets are written in preview.
3. Confirm Import now to schedule mock actions. The existing Celery Beat scan dispatches up to 200 queued tickets per pass every 30 seconds after a 15-second grace period. Expect several minutes for 1,000 tickets.
4. Filter by buyer. The lifetime line covers all that buyer's orders and shows the highest recorded risk across their profile and orders. Individual decisions use the greater of profile risk and the current order's risk. Cards cover the selected buyer and batch. State filters only affect the table.
5. Select Inspect on a row to review evidence. Customer profiles have separate prior-action and claim histories. The first qualifying action may be automatic. A second request from that buyer within 30 days of a remedy requires review.

## CSV format

Use UTF-8, up to 4 MB and 5,000 rows. Column order matters.

```csv
claim_id,order_id,complaint,issue,action
EX-001,IN-ORD-00005,सामान टूटा है,damaged,replacement
```

The server derives owner and payment from the stored order. Legacy six-column files with method appended remain supported so contradictory payment claims still reach review. Issue (damaged, wrong, missing) and action (refund, replacement) are supplied labels. For unlabelled files see [three-column triage](classification.md). Invalid or out-of-scope orders reject the whole file. Retries use the exact file digest and original claim IDs. For incremental imports send only new claims. One remedy per order is enforced even across batches.

## Individual buyer test

CUSTOMER_TOKEN still belongs to the primary account. The reviewer can access only that account and profiles linked to its desk. Synthetic profiles have no login until you issue one. On macOS this command rotates IN-0002's token and copies it directly to the clipboard:

```sh
docker compose run -T --rm --no-deps verify python -m app.customers --rotate-token IN-0002 | pbcopy
```

Paste into the customer field. IN-0002 owns IN-ORD-00005 through IN-ORD-00008. A request for another buyer's order returns 404. Only a digest of the random token is persisted. Use a dedicated local database per installation. This is a single merchant, with one reviewer identity. The profiles use generated IDs, ten cities, simulated risks and four orders each. The 1,000 complaints use repeated Hindi, English and Hinglish templates. They are load fixtures, not independent language evaluation data.

## Validation

On a separate disposable database with no Beat worker or real data, run `docker compose run --rm --build verify python -m tests.customers`. This inserts fake customers, posts mock refunds, verifies cross-customer isolation and imports all 1,000 claims twice. Tests call the worker function directly on individual claims. They do not wait for all 1,000 tickets to resolve.
