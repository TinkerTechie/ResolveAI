# Verification record
Linux, Python 3.12, PostgreSQL 17.12, pgvector 0.8, pg_trgm, Redis 8.0.2. Services started as processes, not containers.

- Fresh migrations through 004 passed. Separate restricted-role check exercised refund and medical escalation.
- 10 pytest checks passed, including blank JPEG OCR, generated audio with stub ASR, S3 emulation and input handling.
- Parallel HTTP requests through ASGITransport and concurrent worker coroutines produced one action. Duplicate decisions were replay-safe. SQL rejected audit mutations and an unbalanced journal. The test confirmed order rollback.
- A separate real Celery worker with Redis processed an API-submitted COD replacement. Attachment processing through live MinIO remains unverified.
- Saved 70-case evaluation in evals/results.json. An independent repeat after integration checks yielded 95.7% cache hits and 23.495 ms p95. This variation illustrates sensitivity to warm caches and concurrent work.
- JavaScript syntax and YAML parsing passed. Docker builds, browser interaction, real provider calls, staging throughput and operational recovery are outstanding. See release gates in the README.
