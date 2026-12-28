# ResolveAI Operations add-on

Extract ResolveAI-Operations.zip into Downloads. In the existing ResolveAI folder (the one containing docker-compose.yml), run:

```sh
python3 ~/Downloads/ResolveAI-Operations/install.py
docker compose up -d --build api web
```

Open http://localhost:8080 and hard-refresh with Cmd+Shift+R. Enter the reviewer token in the existing right-hand pane, then use Load dashboard at the top. Use only your local sandbox with test records. Keep access tokens private.

## Try a file

Choose operations-sample.csv in your project. Validate CSV is read-only. Import now creates real tickets in the local database and may trigger mock remedies. All five orders must already exist for the configured CUSTOMER_ID. If fixtures are missing in a disposable environment, run:

```sh
docker compose run --rm verify python -m app.seed --fixtures
```

The five sample orders exclude DEL-101. All share a buyer, so the existing repeat-claim checks can send every row to review. Select the batch or All commerce tickets. Filter the table by status, then click Inspect for the existing trace and approval flow. Cards cover the selected batch regardless of table filter. The refund total includes only posted mock refunds, excluding replacements. The latest 50 batches are listed. The dashboard refreshes every eight seconds. The existing Celery Beat sweep checks every 30 seconds for queued records older than 15 seconds, up to 200 at a time. A large batch can take many minutes. For a stalled queue check docker compose logs --tail=60 beat worker.

## Contract

UTF-8 comma-separated file up to 4 MB and 5,000 records. Header order is exact. Quote text with commas. Use nonempty fields. claim_id is a unique stable source identifier with 1–64 ASCII letters, numbers, hyphens or underscores. order_id must already belong to the configured customer. issue must be damaged, missing or wrong. action must be refund or replacement. method must be UPI or COD. The operator provides these fields. The server checks them against independent order evidence. This version does not infer a remedy from free text.

The preview and final submission both validate the entire file. A single malformed or unknown order rejects the batch. Exact byte-for-byte retries are safe. Changed files reusing previous claim IDs are rejected, including changes to whitespace or line endings. For incremental uploads send only new complaints with new IDs. Never assign a new ID just to retry an old complaint. Existing single-ticket entries have no external claim ID. The one-remedy-per-order database constraint still applies.

No migration, additional dependency or Docker Compose change is needed. This adds operations reporting within the existing single-customer boundary. It does not provision new orders, support different customers in one CSV, handle Excel workbooks, upload media in bulk or detect emerging clusters.

## Verification and rollback

The standalone API test creates an order and may post a mock action under your configured buyer. Run only against an isolated test database with Beat stopped to avoid racing the direct worker invocation. Use docker compose run --build --rm verify python -m tests.operations. The backend and concurrent upload checks passed on PostgreSQL 17 in development. Browser and Docker execution on your Mac remain to be checked.

The installer appends code to app/main.py, web/ui.js and web/style.css. Originals are stored in .operations-backup. Keep this backup local and exclude it from version control and Docker builds. The installer leaves .env, docker-compose.yml, volumes and the MinIO image unchanged. To undo the source changes before further edits:

```sh
python3 ~/Downloads/ResolveAI-Operations/install.py --undo
docker compose up -d --build api web
```

Undo does not delete imported tickets, audit records or journal entries.
