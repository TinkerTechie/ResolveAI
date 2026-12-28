# Integrated release

On the existing portal branch and database (005l), back up first. Use the same Compose project as before. Keep standalone Phase 6 databases separate because their migration 006 has a different parent. Never run test fixtures on customer data.

```bash
export COMPOSE_PROJECT_NAME=resolve55
bash infra/backup.sh backup
docker compose build verify
docker compose up --build -d
docker compose exec api python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/ready').read())"
```

Customer sign-in is at http://localhost:8080/ and the Staff sign in link opens http://localhost:8080/staff. Sign out before switching accounts in the same browser. The API still checks every permission. For an end-to-end test use a synthetic purchase from [merchant import](operations.md), submit a complaint as the matching verified customer, inspect as manager, then check the original customer's history. The mock ledger never sends money.

## Reliability

From a local Mac with Docker Desktop and .env configured run `COUNT=200 CLIENTS=10 bash infra/drill.sh` first. Run `bash infra/drill.sh` for 10,000 orders, 100 concurrent clients, duplicate retries and one extra competing claim. It creates and removes an isolated project with temporary volumes. Allow substantial disk and CPU time. A single synthetic buyer exercises the repeat guard and contention. This is a worst-case workload, not representative customer traffic. The test interrupts workers with queued work, waits for intake, disconnects Redis, verifies degraded readiness, restores services and checks final ticket counts and balanced refund entries. HTTP timings exclude login and worker completion. The 15-minute login lifetime can cause failures on a slow machine. Inspect failures before making any capacity claims.

## Monitoring

```bash
python3 infra/monitor/setup.py
docker compose -f docker-compose.yml -f compose.monitor.yml up -d --build
```

Open http://localhost:3000 with admin and the generated password in private/monitor/grafana.env. Select ResolveAI operations. View active alerts at http://localhost:9090/alerts. Prometheus uses a separate read-only scrape credential. External paging needs a configured destination. Keep management ports local.

## Indian complaints

Use authorized, human-labeled data after removing identifiers and confirming retention permissions. Save private/labels.csv with header buyer_group,split,label,complaint. Use pseudonymous customer groups, train or test, and damaged/missing/wrong/other. Hold out later buyers. The trainer rejects cross-split duplicates and overlapping buyers. Automated filters alone cannot anonymize data. No private corpus is included.

```bash
uv sync --frozen
uv run python -m evals.classification
uv run python -m evals.train private/labels.csv private/candidate
```

Review metrics.json and incorrect classifications before promoting the candidate directory to private/release. Keep the previous version. Run `docker compose -f docker-compose.yml -f compose.model.yml up -d --force-recreate api worker`. The character model fits from the mounted training examples on first use. Import claim_id,order_id,complaint in batches up to 5,000. Every inferred remedy requires review. A low-confidence prediction requires manual follow-up. No label authorizes a refund.

## Optional multimodal service

```bash
docker compose -f docker-compose.yml -f compose.media.yml up -d --build
docker compose -f docker-compose.yml -f compose.media.yml logs -f media
```

Wait for model downloads and startup. CPU inference needs several GB of RAM. Whisper small transcribes up to 60 seconds. Tesseract reads Hindi and English. CLIP provides an uncalibrated visual hint for clear photos. Timeout, unavailable model, blurry image and conflicting evidence require manual review. Never treat a visual hint as damage or fraud verification. Validate model licenses, weights and accuracy before use. Use multiple -f options together to keep enabled overlays.

## Staging deployment

Use a dedicated Linux VM with Docker Compose, DNS pointing to that server and only HTTPS/HTTP plus restricted operator access exposed. Clone the branch and run python3 env_init.py for a fresh installation. Configure the external Google redirect and SMTP credentials privately. Export DOMAIN as the hostname without a scheme. Run `bash infra/deploy.sh`. Create staff with app.accounts as described in access.md. Caddy handles TLS. The deployment script backs up an already-running local database before upgrades. Test restore on separate infrastructure and back up objects separately. The stack is single-host and needs additional operational/security review before public use.
