# Phase 6 · First supervised triage baseline

Use the Phase 5 seed instructions first. Rebuild with `docker compose up -d --build` to install scikit-learn and apply migration 006. Keep your existing .env and volumes. The operations screen accepts the new UTF-8 header below as well as existing five- and six-column files.

```csv
claim_id,order_id,complaint
NLP-001,IN-ORD-00007,damaged
NLP-002,IN-ORD-00008,सामान नहीं मिला
NLP-003,IN-ORD-00011,packet phata hua hai
```

These synthetic orders intentionally exercise review. Use only a sandbox. Validate first. Import creates tickets. Inspect each to see its predicted label, model score and rationale. All inferred requests require human review, including high-scoring ones. A submitted ticket can affect the customer's repeat-claim count. No inferred request can automatically post a remedy. A policy rule suggests refund for UPI and replacement for COD only when the model returns an issue. This is a proposal, not a prediction of the customer's preferred remedy. Check independent order evidence before approving. Unknown cases need follow-up and cannot be approved through this path.

## Evaluation and limits

Run `uv sync --frozen` and `uv run --frozen python -m evals.classification`. The training file contains 80 hand-authored examples across damaged, missing, wrong, and other. The first inference in each API process fits a cached four-fold sigmoid-calibrated character TF-IDF SVM. A word TF-IDF logistic regression provides a comparison. The text is normalized and redacted. No customer text is sent to external services for this path.

On 24 separate handwritten smoke examples, the word baseline scored 0.875 accuracy and 0.873 macro F1. The character model scored 0.917 accuracy and 0.912 macro F1 before abstention. Only 7 of 24 examples received actionable labels after the 0.60 threshold and other safety filters. Scores are model outputs, not verified probabilities of a valid complaint. This tiny set includes overlapping vocabulary and cannot measure performance on real Indian complaints. No severity model, language detector, transformer or independently annotated field benchmark is included yet.

Run `docker compose run --rm --build verify python -m tests.classification` on an isolated test stack with Beat stopped. The test inserts synthetic orders and one manually approved mock action. The regular labelled workflow is unchanged.
