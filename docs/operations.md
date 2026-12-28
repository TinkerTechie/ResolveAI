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

1. Hard-refresh http://localhost:8080. Sign in as a manager or admin.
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

After seeding, create a login with `docker compose run --rm verify python -m app.accounts create buyer2 --role customer --buyer IN-0002`. Sign in as buyer2. IN-0002 owns IN-ORD-00005 through IN-ORD-00008. Other customers’ orders return 404. These synthetic complaints are load fixtures.

## Validation

On a separate disposable database with no Beat worker or real data, run `docker compose run --rm --build verify python -m tests.customers`. This inserts fake customers, posts mock refunds, verifies cross-customer isolation and imports all 1,000 claims twice. Tests call the worker function directly on individual claims. They do not wait for all 1,000 tickets to resolve.

## Merchant orders and customer history (005l)

Managers and admins can expand **Import merchant orders** on the dashboard. Export only trusted purchases from the merchant system. Use verified emails from this desk. Never use customer-provided spreadsheets as order evidence. Preview the UTF-8 CSV and confirm the import. Orders and complaints use separate files.

```csv
order_id,email,product,amount,method,delivered
DEL-9001,buyer@example.com,Wireless earbuds,1499.50,UPI,2026-12-27
```

Replace the example email with the verified Google login or verified email/password account. Choose a unique uppercase order ID, a positive INR amount, UPI or COD and an actual delivery date in ISO format. Legacy username-only accounts cannot be matched by email. Files allow 500 rows and 500 KB. Imports revalidate every row, skip identical orders, and roll back on conflicts. Email matching cannot independently establish purchase ownership. Orders require human review for remedies and have no pre-confirmed defect.

Customers see their orders and latest 100 complaints. Refunds are mock ledger entries and replacements are instructions only. The visible dashboard refreshes every 20 seconds for in-app status changes. Profile edits change only the display name. Test on disposable data with `docker compose run --rm --build verify python -m tests.portal`.
