# Architecture defense · 60 seconds

**0–15 seconds** A customer submits a structured remedy request with Hindi, Hinglish or English context. FastAPI binds an idempotency key to the authenticated customer and a request fingerprint. PostgreSQL stores the intake before Celery receives a task. A periodic scan recovers missed dispatches.

**15–30 seconds** LangGraph routes media to OCR, PDF extraction or a Whisper endpoint. We treat every attachment as untrusted. An adapter compares structured claims to independent records. Hybrid retrieval supplies versioned policy citations. Only policy IDs enter the similarity cache. We never cache a financial decision.

**30–45 seconds** The worker serializes actions by customer, locks the order and checks risk, amount, payment, age and evidence. PostgreSQL enforces one remedy per order. A deferred constraint aborts any refund missing its equal and opposite journal entry. No money leaves this ledger.

**45–60 seconds** All audit modes stop for a reviewer. PostgreSQL stores the evidence packet. On resume, the graph reconstructs the interrupt without replaying previous writes. Reviewers see source excerpts, decision rules, query digests and timings. My next release gate is independent testing with noisy multilingual evidence and operational failure drills.
