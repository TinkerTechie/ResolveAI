# Multi-label review lab

Run this single-reviewer tool on your own Mac from the repo root. It reads the private review pool, never tickets or the financial ledger. Do not expose port 8765, proxy it or run on a shared machine. Local processes can access it. No Docker rebuild is needed.

```bash
uv run --frozen --python 3.12 python -m lab.server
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
| other | A clear opinion outside these categories, alone |
| insufficient_information | Too little information to identify a topic, alone |

For example, a working headset with great sound and a refused return gets quality_issue positive and return_issue negative. Reserve mixed for opposing opinions about the same aspect. A bare “do not buy” is insufficient_information negative. Mark language as Hinglish only for code-mixing, not simply because Hindi uses Latin letters.

## Prioritize and evaluate

After 20 non-excluded training reviews, at least two categories must each have three examples with the label and three without it. Prioritize uncertain reviews fits word logistic regression and sorts remaining training items by the nearest decision boundary. This ranking is a heuristic. It never reads blind examples or accepts labels automatically.

The 150 blind examples are a deterministic sample of remaining low-rated reviews with normalized text overlap removed. They do not show suggestions. Saving or excluding a blind example is final in this tool. Skip when uncertain. No buyer identity is available, so this does not establish buyer-level independence. Near duplicates and source bias can remain. Use a separate annotator when available.

Save dataset version writes a content-addressed JSONL snapshot of saved decisions. Copy the command shown under the dashboard to run the benchmark in another terminal. The minimum smoke run needs 20 training and 10 blind non-excluded items and at least two classes. For a final comparison, freeze the taxonomy and model choices before evaluating on the complete blind set. Repeated tuning against the same test scores invalidates a final holdout.

The benchmark fits one-vs-rest word logistic regression and character SVM for category prediction and joint aspect/sentiment prediction separately. It stores per-class precision, recall, F1 and support plus micro and macro F1 in private/reviews-v1/versions beside the snapshot. Missing training classes cannot be learned. The benchmark does not deploy models, authorize actions or update live classifiers. Never commit private data or publish results without verifying rights.
