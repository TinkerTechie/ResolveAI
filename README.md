# ResolveAI

[Integrated setup, stress tests, training and deployment](docs/release.md) · Customers use `/` and reviewers use `/staff`.

[Phase 5 setup and multi-customer CSV instructions](docs/operations.md) · Existing Phase 5.5 installations should run `python3 env_init.py --add-login` and rebuild both the stack and verify image. See [account setup](docs/access.md).
A local operations service for Indian commerce with human-only evidence review for three other domains. This is a release candidate for controlled testing. Do not expose the Compose stack or use real medical, customer or payment data. No provider can transfer funds. Replacements are recorded instructions, with no shipment or inventory integration.

## Start on your Mac
Use Docker Desktop with Compose v2 and Python 3.11–3.13. From the folder containing docker-compose.yml run

```sh
python3 env_init.py
docker compose config -q
docker compose up --build -d
docker compose ps -a
docker compose run --rm verify python -m app.seed --fixtures
```

Open http://localhost:8080. The migration job should exit with code 0. Create a [named account](docs/access.md) and sign in. The generator refuses to overwrite an existing .env. For shutdown use `docker compose down`. The named volumes retain state. Stop and inspect `docker compose logs migrate worker` on failures. Full checks and assumptions for each batch are in [verification](docs/verification.md). Review the [60-second defense](docs/defense.md).

### Exercise the workflow

Run each example with an unused order. These fixtures share one buyer so an earlier remedy deliberately triggers repeat review. To exercise COD auto-replacement first, use a separate disposable Compose project with its own volumes. The fixtures are opt-in and never reset redeemed orders.

| Domain | Record | Inputs | Expected behavior on fresh records |
|---|---|---|---|
| commerce | DEL-101 | UPI, refund, damaged, सामान टूटा है | INR 1,499.50 journal |
| commerce | BLR-102 | COD, replacement, damaged, packet tuta hai | Recorded replacement |
| commerce | PUN-103 | UPI, refund, missing, item nahi mila | Expired → review |
| commerce | MUM-104 | UPI, refund, damaged, broken | Risk 95 → review |
| commerce | HYD-105 | UPI, refund, wrong, wrong item | Above cap → review |
| commerce | LKO-106 | COD, replacement, damaged, damaged | Missing independent evidence → review |
| medical | MED-01 | bill_inr=1450 | Contradicts 1200 |
| engineering | ENG-01 | depth_mm=100 | Contradicts 80 |
| civic | CIV-01 | complete=yes | Contradicts no |

Choose Queue or Inspect to view references and SQL templates. Accepting an audit archives a review decision only. It cannot create a commerce action. To approve a commerce exception, select confirmed or exception, verify independent evidence, and confirm the specific ticket. A COD refund or an already resolved order still blocks. Changes to an order require a new examination. For additional records an operator must provision authenticated orders and independently validated facts via a protected ingestion process. Customers cannot write those tables.

## API contract
Use Authorization Bearer credentials. Ticket creation, import and decision requests require an Idempotency-Key of 12–100 letters, digits, underscores or hyphens. Keep the same key for retries. Reusing it with a changed body returns 409. Use the short-lived token from POST /api/auth/login with JSON username and password as ACCESS_TOKEN.

```sh
curl -fsS http://localhost:8080/api/tickets -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Idempotency-Key: case-20261228-1001' \
  -F 'payload={"domain":"commerce","order_id":"DEL-101","issue":"damaged","action":"refund","method":"UPI","message":"samaan toota hai"}'
```

Add -F file=@note.wav for optional media. GET /api/tickets/{uuid} returns the public state. The admin credential adds the packet and trace. GET /api/review lists pending work. POST /api/tickets/{uuid}/decision accepts a JSON object with boolean approve and note (confirmed, exception, conflict or insufficient). Reviewer-only GET /api/tickets/{uuid}/attachment logs access and downloads untrusted bytes. Open in an isolated environment. Do not paste credentials into tickets.

## Design and trade-offs

- Intake commits a unique customer/key and SHA-256 request fingerprint. Celery carries only a ticket ID. Beat rescans queued work every 30 seconds. The sweep can duplicate deliveries. Locks and state transitions make completed work idempotent. A broker outage leaves a visible queue. Persistent poison jobs require operator triage.
- The worker locks a ticket, serializes by buyer with a transaction advisory lock and locks the order FOR UPDATE. The server obtains the full amount from NUMERIC(12,2) and uses the original instrument. Automatic eligibility requires a matching trusted issue, strict text intent, payment agreement, age 0–7 days, risk below 30, at most two distinct claimed orders in 30 days, no recent remedy, no attachment and a cited controlling policy. There is one remedy per order. The DB checks a second time and uses deferred constraints to reject one-sided journals. Positive returns expense offsets negative customer payable. Reversals and partial returns are outside this scope.
- LangGraph interrupts on uncertainty. The stored packet and ticket state are the durable checkpoint. A new graph re-enters only the interrupt on resume. There is no replay of intake, external providers or posted journal entries. No auto action is allowed for medical, civic or engineering claims. Structured fields are compared exactly against trusted records with contradiction-first ordering. A submission citation identifies an allegation only. Extra prose is context, not automatically converted into facts.
- OCR and blur detection use Tesseract English/Hindi and image gradients. Neither establishes authenticity or damage. PDFs use the first three text pages. Audio is normalized with ffmpeg up to 60 seconds. To enable ASR, provide a private OpenAI-compatible Whisper transcription endpoint in WHISPER_URL including its path and optional WHISPER_KEY. Missing or failed providers still force review. Only normalized signals are surfaced. Raw media stays in restricted object storage except when configured ASR processes the audio.
- Policy ranking combines tsvector cover-density rank, trigram similarity and vector cosine. Default vectors hash normalized concepts. For actual learned embeddings configure EMBED_URL with an OpenAI-compatible embeddings endpoint and EMBED_MODEL for a 384-dimensional multilingual model before first migration. Use consistent credentials/network controls and versioned policy IDs. Switching models requires rebuilding policy vectors. Encoder mismatch yields no evidence. Redis caches policy IDs for five minutes with cosine threshold 0.985, separated by domain and policy fingerprint. No customer text or action is cached. Cache lookup can fail open to SQL, while missing authorization evidence fails closed to review.
- The admin dashboard polls and displays rule outcomes, versioned chunks, SQL templates, digests and application elapsed time. Bound values and internal reasoning are excluded. Immutable triggers and runtime grants prevent ordinary mutation of journals and audit entries. Database owners can still change triggers. An independent append-only sink is needed for tamper evidence against administrators.

## Evaluation

See evals/results.json. Seventy synthetic cases evaluate adapter routing, exact reference matching and retrieval. They include noisy transcripts, injection strings, attachment flags, fraud indicators and three audit domains. Four distinct queries recur, so the cache rate is deliberately high. p95 covers retrieval and adapter logic only. Accuracy is fixture agreement. Citation matching checks source text, not semantic entailment. There are separate real concurrency and rollback tests. The input tests decode a generated WAV with stub ASR and pass an actual blank JPEG through OCR. No real-world accuracy, voice reliability, fake-photo detection rate, end-to-end latency or savings claim follows from these numbers.

## Release gates
1. Run the full Compose CI on a clean machine. Verify pinned images, MinIO access, media roundtrip, mobile UI and provider contracts. Pin approved image digests and scan them before release.
2. Add MFA, explicit reviewer assignments and independent approval for overrides. Separate customer and reviewer devices. Replace MinIO root credentials with bucket-scoped service identities. Require TLS, secret rotation, encryption, incident response and network isolation.
3. Validate policy text, threshold calibration, time zone, claims and order feed with business owners. The reference check uses database current_date. Sign and version order evidence. Redaction is heuristic. Secure retained free text, set deletion schedules for media and orphaned objects, sandbox media parsing, scan uploads and review privacy requirements before real use.
4. Load-test contention, reconcile journal totals, test backup recovery and worker crashes. Monitor queue age, stuck claims, external failures and rejected mutations. Add durable dead-letter handling, quotas, external audit export and reviewed data retention. Use real annotated multilingual inputs and signed evidence for acceptance.
5. The frontend supports one intake exchange per ticket with live state updates. Follow-up chat, generative models, clinical decisions, engineering certifications, payment settlement, WhatsApp approvals and multi-tenant billing are outside this build.

### Phase 5.5 reliability checks

See [worker recovery, monitoring and restore drills](docs/hardening.md) before updating an existing database. This branch starts from Phase 5. Use a separate Compose project if you already applied Phase 6.

[Indian review data and annotation guide](docs/reviews.md)

[Multi-label review lab and model comparison](docs/lab.md)
