# Multi-label review lab

Run this single-reviewer tool on your own Mac from the repo root. It reads the private review pool, never tickets or the financial ledger. Do not expose port 8765, proxy it or run on a shared machine. Local processes can access it. No Docker rebuild is needed.

```bash
uv run --frozen --no-dev --python 3.12 python -m lab.server
```

Open http://127.0.0.1:8765 in a browser. If the source files are absent, follow [review setup](reviews.md) first. Keep the original queue and pool. The single-label fields in queue.csv are ignored. Decisions persist under private/reviews-v1/annotations.sqlite. Stop with Ctrl+C before backing up the private directory.

## Label the training set

Choose the language. Select a sentiment for every relevant aspect. Leave unrelated aspects blank. The rule hints are optional and can be wrong about negation, sarcasm or the target of an opinion. Apply suggestions copies them into the form. Only Save & next stores labels. Training decisions can be revised by returning to the review. Use Skip to defer a hard example. Exclude sensitive, unreadable or irrelevant material.

| Aspect | Use for |
|---|---|
| damaged | Physical damage such as a crushed box or cracked glass |
| defective | An item fails to function or stops working |
| missing | Missing items, empty parcels or a stated non-delivery |
| wrong_product | The buyer received a different item or variant |
| delivery_delay | Late arrival or shipping delays |
| quality_issue | Poor materials, finish, camera or sound quality |
| performance_issue | Lag, speed, overheating or battery performance |
| refund_issue | A refund request, delay or dispute |
| return_issue | Refusal, return policy, exchange or replacement |
| payment_issue | Failed or duplicate charges |
| misleading_description | A discrepancy with a listing, feature or advertisement |
| comfort | Fit, discomfort and ear pain |
| durability | Longevity or wear over time |
| value_for_money | Price relative to benefit |
| other | A clear opinion outside these categories, alone |
| insufficient_information | Too little information to identify a topic, alone |

For example, a working headset with great sound and a refused return gets quality_issue positive and return_issue negative. Reserve mixed for opposing opinions about the same aspect. A bare “do not buy” is insufficient_information negative. Mark language as Hinglish only for code-mixing, not simply because Hindi uses Latin letters.

## Prioritize and evaluate

After 20 non-excluded training reviews, at least two categories must each have three examples with the label and three without it. Prioritize uncertain reviews fits word logistic regression and sorts remaining training items by the nearest decision boundary. This ranking is a heuristic. It never reads blind examples or accepts labels automatically.

The 150 blind examples are a deterministic sample of remaining low-rated reviews with normalized text overlap removed. They do not show suggestions. Saving or excluding a blind example is final in this tool. Skip when uncertain. No buyer identity is available, so this does not establish buyer-level independence. Near duplicates and source bias can remain. Use a separate annotator when available.

Save dataset version writes a content-addressed JSONL snapshot of saved decisions. Copy the command shown under the dashboard to run the benchmark in another terminal. The minimum smoke run needs 20 training and 10 blind non-excluded items and at least two classes. For a final comparison, freeze the taxonomy and model choices before evaluating on the complete blind set. Repeated tuning against the same test scores invalidates a final holdout.

The benchmark fits one-vs-rest word logistic regression and character SVM for category prediction and joint aspect/sentiment prediction separately. It stores per-class precision, recall, F1 and support plus micro and macro F1 in private/reviews-v1/versions beside the snapshot. Missing training classes cannot be learned. The benchmark does not deploy models, authorize actions or update live classifiers. Never commit private data or publish results without verifying rights.

## Optional Ollama pilot on an 8 GB Mac

Keep Ollama running with gemma3:1b installed. Stop other memory-heavy applications if necessary. Start the lab with the command above. Select 25 reviews and Start / resume. The worker connects only to 127.0.0.1:11434 with HTTP proxy handling disabled. It sends just the review text, one request at a time. A JSON schema bounds the categories, language and sentiment output. After three invalid outputs the review moves to Disagreements with a reason and the batch continues. Identical labels collapse into one. Opposing sentiments for the same aspect trigger a retry. Three failed HTTP requests pause the worker for provider troubleshooting. A pause can discard an in-flight result. Completed suggestions are committed individually to annotations.sqlite. Resume processes the next unprocessed batch, even after restarting. Keep the same local model tag throughout a run.

The pool excludes blind texts and their normalized equivalents. Existing manual labels take priority. Disagreements shows up to 100 unreviewed drafts with mismatched rules or unclear language. Random audit hides suggestions for up to 100 unreviewed drafts in deterministic shuffled order. Audit first, before correcting disagreements. Select language and aspect sentiments independently. The match count combines all reviewed drafts, excluding exclusions, and compares the exact aspect-to-sentiment mapping. It is not a calibrated confidence or unbiased estimate of model quality.

Export provisional writes only unreviewed, exact rule matches with known language to a separate private JSONL file. Rules and a small model can agree and still be wrong. Use these only for exploratory training. They cannot authorize operational decisions. Save dataset version still uses only manual decisions. Stop the server before backing up local data.

## Automated experiments

Run `bash infra/review-lab.sh` to prepare missing data on first use and launch the local lab. The launcher stops on partial datasets. For subsequent runs it reuses the existing queue. Keep Ollama available on port 11434. Select Train after batch and run a small batch. A completed batch triggers one training attempt. Pausing skips training. Ineligible runs preserve drafts and display the missing requirements.

Train & evaluate combines eligible exact matches with human decisions. The minimum is 20 training records across two categories and ten human blind reviews. Rules do not establish correctness. At 60 human training records with at least two labels represented by ten positive and ten negative membership examples each, three-fold sigmoid calibration can withhold provisional examples fully covered by those labels. The minimum binary agreement threshold of 0.75 is experimental. This checks aspect membership only. Unsupported categories continue under the original exact-match heuristic. Top 10 uncertain prioritizes withheld drafts. Export provisional contains the raw matches before this filter.

Model selection needs ten human training records across two classes. Three training folds score the word and character models on held-out human training examples using micro F1. The higher score wins separately for each task, with word logistic regression winning ties. Scores on the low-rating blind set remain separate. Test-only labels count as misses. The report includes precision, recall, F1 and per-label confusion matrices in TN/FP, FN/TP order. With too little human training data the experiment compares both models without saving a winner.

Snapshots, metrics and selected v2 model artifacts stay in private/reviews-v1/versions. Only load trusted local joblib files. Download evaluation report saves aggregate metrics. Staff can open the JSON under Compare models in their own browser. This does not promote the lab classifier to the ledger. Rising issue badges use rolling ticket counts, including imports, with at least five recent tickets, three more than the previous week and at least 50 percent growth when the previous count is nonzero. They are triage hints, sensitive to import and traffic volume.

[Local verification and Antigravity handoff](antigravity.md)
