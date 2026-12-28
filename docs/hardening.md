# Phase 5.5 operations

Use a disposable Compose project. Avoid running two branches against one database.
Revision 005i follows 005h and 005. Rebase the separate Phase 6 migration onto 005i before combining branches.
The local web port must be free. Use fresh credentials and keep backups outside version control.

```bash
export COMPOSE_PROJECT_NAME=resolve55
docker compose config -q
docker compose up --build -d --wait
docker compose run --rm verify python -m tests.hardening
docker compose run --rm verify python -m tests.live
docker compose run --rm verify python -m tests.load
archive=$(bash infra/backup.sh backup)
bash infra/backup.sh drill "$archive"
```

The hardening test creates a blocked fixture. The load probe issues 100 authenticated reads across five clients directly to the API. It excludes Nginx, worker throughput, concurrent writes and attachment processing. Compare p95 with a representative queue and deployment workload before setting a service objective.

## Worker failure

Keep the 100-second lease longer than the 85-second Celery hard limit. PostgreSQL records each attempt before execution. The existing row lock and ledger constraints protect mutations. Beat checks every 30 seconds and dispatches up to 200 eligible tickets per pass. After four unsuccessful leases the next reservation blocks the ticket and records retry_exhausted. A crash immediately after reserving counts as an attempt. A database outage delays reservation and recovery. A stopped beat prevents retries.

Inspect worker logs, dependency health and the following reconciliation query. Keep blocked tickets on hold until an operator has verified the cause and checked recorded actions. There is no automatic replay after exhaustion.

```sql
SELECT t.id,t.attempts,l.created_at,a.kind
FROM tickets t JOIN audit_logs l ON t.id=l.ticket_id
LEFT JOIN ticket_actions a ON t.id=a.id
WHERE l.event='retry_exhausted' ORDER BY l.created_at DESC LIMIT 50;
```

## Monitoring

Internal API port 8000 serves /live and /ready. Readiness tests PostgreSQL schema access and Redis within three seconds. Check MinIO and worker processing separately with tests.live in staging. Docker health alone does not restart a hung process. The internal /metrics endpoint exposes database-wide queue gauges to an authenticated admin. Keep it off the public proxy. For a private test scrape use job name resolveai and a protected bearer credential file. Load infra/alerts.yml in Prometheus. Set up a dedicated read-only metrics identity and test alert delivery before deployment. Metrics scan the tickets table so measure cost before frequent polling.

## Recovery

The backup command writes a private local PostgreSQL archive. Schedule it on the Compose host from the repository directory with BACKUP_DIR set to an encrypted volume. Replicate off-host, enforce retention and alert on failures. The drill uses a fresh temporary database on the same server, skips permissions, checks refund journals and removes only the database it created. Allow room for a second copy. Use only trusted dumps. Separately protect MinIO objects, secrets and roles. Test a full isolated recovery with those dependencies before relying on backups. Neither off-site storage nor a scheduler is provisioned here.
