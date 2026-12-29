# Indian commerce review pool v1

Run from the repository root with Python 3.11+ using `python3 -m evals.reviews`. No credentials, database or model are needed. The output lives under private/reviews-v1, excluded from Git and Docker. Each source CSV is checked against a pinned SHA-256. If Kaggle asks for sign-in, download the same version into that directory using the ZIP filename below. A rerun refuses to overwrite queue.csv.

## Source register

The Kaggle API lists each upload as CC0 Public Domain. This records the uploader's declaration. Underlying review rights, individual author consent and collection methods are not independently verified. Keep text private, review remaining personal data manually, and establish permission before distribution or production training.

| Source | Version | ZIP filename | Original rows | Unique retained in import order |
|---|---|---|---:|---:|
| [naushads](https://www.kaggle.com/datasets/naushads/flipkart-reviews) | 3 | naushads.zip | 9,374 | 6,864 |
| [kabirnagpal](https://www.kaggle.com/datasets/kabirnagpal/flipkart-customer-review-and-rating) | 3 | kabirnagpal.zip | 9,976 | 6,773 |
| [harishedison](https://www.kaggle.com/datasets/harishedison/flipkart-reviews-sentiment-analysis) | 1 | harishedison.zip | 2,304 | 1,214 |

The [Hugging Face intent card](https://huggingface.co/datasets/karanverma19/Multilingual_Customer_Support_Intent_Dataset_for_Indian_Contexts) declares Apache-2.0. Run `python3 -m evals.reviews --audit-hf` to reproduce the domain counts. Only 19 of 41 queries are e-commerce. The intent taxonomy differs and original collection provenance is unclear, so these examples are excluded.

## Annotation

The filter excluded 2,476 quality failures, 251 potentially sensitive or unsafe rows and 4,076 normalized duplicates. Among 14,851 retained reviews, 2,053 have ratings of 1 or 2. Only 2 contain Devanagari and 75 trigger Roman Hindi keyword hints. These hints are unreliable and the rest are unclassified.

The 300-row discovery queue uses low ratings, prioritizes language hints and likely issues for 200 slots, then adds 100 hash-ordered remaining rows. This sampling is biased. Never use its scores to estimate production accuracy. pool.jsonl stores the source, rating, normalized identifier, text and language hint. Annotators see only ID and text plus two blank columns.

Keep the ID and complaint unchanged. Fill language with en, hi, hinglish, other or unclear. Use one label:

- damaged for explicit physical damage such as a cracked screen on arrival.
- wrong for receiving a different item, size or variant than ordered.
- missing for absent contents or a stated non-delivery.
- other for unrelated complaints such as poor battery life or slow service.
- exclude for sensitive data, ambiguity, multiple competing issues or insufficient context.

Save as UTF-8 CSV and run `python3 -m evals.reviews --check`. Have a second reviewer independently label a subset and resolve disagreements. No trustworthy buyer group is present, so do not fabricate one or feed the queue directly to evals.train. Obtain authorized support cases with pseudonymous buyer groups for the independent benchmark.
