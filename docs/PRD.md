# ResolveAI | Product requirements document

**Version 1.0 · 30 December 2026 · Proposed pilot · English**<br>
**First market** India · Earbuds and headphones<br>
**Primary decision** Which product fits this buyer's needs, and what evidence supports that choice?

> A commuter needs calls to work in traffic. A high overall rating can hide weak outdoor microphone performance. ResolveAI should let the commuter compare that specific experience and let the brand see whether the same complaint is spreading.

## 1. Product decision

Build one evidence service with two views. The shopper view is the first release priority. The brand view uses the same product identities, aspect labels and citations. The proposed first paying customer is an Indian audio brand's product or support lead. Test willingness to pay in a pilot before building billing.

| User | Decision | Successful outcome |
|---|---|---|
| Shopper | Which two or three models should I shortlist? | Understand the trade-off, inspect evidence and reject an unsuitable option. |
| Product lead | Which issue deserves investigation this week? | Find the model, affected use case, change in rate and supporting reports. |
| Reviewer | Can this evidence support a published claim? | Correct an ambiguous mapping or label without changing the original record. |

**Product principles**

- Keep observed feedback, AI interpretation and verified specifications distinguishable.
- Show conflicting evidence. Say “insufficient evidence” when a meaningful comparison is impossible.
- Keep brand payments, discounts and affiliate relationships out of ranking.
- Preserve customer control over preferences, follow-ups and deletion.

**Excluded from the pilot** Universal product coverage, public figure or financial rankings, live payment settlement, automatic defect declarations, real-time ingestion from every network and paid placement. Existing mock commerce resolutions stay separate from public review analytics.

## 2. Starting point and constraints

| Existing component | What it supports | Remaining gap |
|---|---|---|
| [Review pool](reviews.md) | 21,654 raw rows became 14,851 unique reviews. | The processed pool lacks stable product identifiers and event dates. Treat it as development material pending rights review. |
| [Review lab](lab.md) | Ollama drafts, rule checks, human corrections, training snapshots, logistic regression and linear SVM. | The 150 blind examples come from low ratings. They cannot establish general market accuracy. |
| [Operations](operations.md) | Customer and staff flows, tickets, weekly counts and mock remedies. | Ticket creation time includes imports. Build a separate event-time review analysis. |
| [Classification](classification.md) | Existing complaint classification workflow. | The review lab's experimental models require separate validation and serving. |

Only 75 records had possible Hinglish hints and two had Devanagari hints in the current import. These are heuristics. Source additional independently labelled language examples before claiming multilingual performance. Existing tests demonstrate selected software behaviours. No production model accuracy or business impact is claimed.

## 3. Release scope and acceptance criteria

P0 is required for pilot use. P1 follows only after the corresponding evidence is available. Numerical values below are proposed operating defaults to validate.

| ID | Priority | Requirement and acceptance test |
|---|---|---|
| D1 | P0 | Import authorized review CSVs with a preview, row-level rejection reasons and an import manifest. Replaying the same batch adds zero records. |
| D2 | P0 | Resolve brand, model and variant against a catalogue. Quarantine ambiguous names. A wired Buds 2 review must never affect Buds Wireless 2. |
| D3 | P0 | Group duplicate or reposted evidence. A repeated complaint contributes once to a pooled score. Preserve all source references. |
| D4 | P0 | Extract aspect, opinion, polarity, use context, language and supporting text span. Separate product, seller, delivery and support. A late shipment cannot lower microphone quality. |
| C1 | P0 | Search by model or describe a use case in English, Hindi or Hinglish. Show editable inferred preferences and hard constraints before ranking. |
| C2 | P0 | Compare up to three eligible models with dated prices, feature scores, evidence counts and limitations. Unknown mandatory specifications require verification. |
| C3 | P0 | Open any scored feature to inspect supporting and opposing reports, dates, sources and variants where permitted. Every displayed factual summary must link to traceable evidence. |
| C4 | P0 | Collect optional usefulness, missing feature, incorrect claim and reason-for-choice feedback. A correction creates a review task and retains the prior result version. |
| B1 | P0 | Staff filter by product, variant, source, language and period. Show praised features, complaint rates and sample sizes. Filters apply to both numerator and denominator. |
| B2 | P0 | Open an emerging issue to compare time windows, inspect evidence, assign an owner and record an investigation outcome. Mark sparse or import-driven changes clearly. |
| B3 | P1 | Compare like-for-like competitors and track outcomes after a fix. Show differences in price band, coverage, source mix and firmware. |
| C5 | P1 | With separate opt-in, collect purchase confirmation and outcomes after 7, 30 and 90 days. Add 180 days only for the durability study. |
| D5 | P1 | Add approved marketplace and social connectors individually. Support cursors, retries, deletions, source attribution and rate limits. |

### Golden scenario for every release

A shopper asks for earbuds under ₹2,500 for outdoor work calls. The system confirms budget, microphone priority and comfort. A model with unknown price appears under “Verify price.” A model praised for music alone receives no inferred calling score. If no model qualifies, explain which constraint or evidence is missing. Never silently relax the budget.

A brand lead opens the microphone complaints for that model. The dashboard separates outdoor noise reports from indoor call quality and late deliveries. The lead can read contradictory reports, mark a suspected issue for investigation and later compare the same metric after a fix.

## 4. Data and architecture

**Flow** Source connector → validated observations → entity and duplicate resolution → aspect extraction → evidence store → versioned scores and alerts → shopper and brand views → feedback and evaluation.

| Record | Minimum contract |
|---|---|
| Source | Source ID, permitted uses, retention, redistribution policy, last sync and deletion mechanism |
| Entity | Domain, category, canonical ID, brand, model, variant, aliases, specifications, evidence references |
| Observation | Source and native ID, redacted text, entity match and status, event and ingestion times, language, rating scale, duplicate group, permitted citation |
| Aspect claim | Observation ID, aspect ID, opinion span, polarity, context, model version, verification state and optional human correction |
| Offer | Variant, seller, currency, observed price, timestamp and availability |
| Decision | Candidate set, exclusions, preference weights, evidence IDs, score version, uncertainty and display order |
| Outcome | Pseudonymous decision ID, consent, expected and experienced values, follow-up interval, purchase status and correction history |

Unknown values remain null. Rows without dates stay out of trends. Unmatched entities stay out of product scores. Use source-native IDs for idempotency and normalized text plus context for duplicate candidates. Do not merge two short independent comments merely because their wording matches.

**Shared services** FastAPI, PostgreSQL, vector and lexical search, Celery jobs, Redis cache and private object storage. Cache keys include source scope, entity, time window, model and policy versions. Invalidate affected results after correction or removal.

**Extension contract** Each domain adapter declares entity identity rules, taxonomy, admissible evidence, scoring policy, uncertainty rules, permitted actions and evaluation fixtures. New adapters must pass common isolation, citation, missing-data and replay tests. Retain the existing operational adapter's authority over transactions. Review adapters are read-only with respect to financial actions.

| Adapter | Evidence and scope |
|---|---|
| Audio electronics | Variant-specific specifications and firsthand use reports. Separate wired and wireless capabilities. |
| Future financial services | Service experience, documented charges and dispute handling. Separate opinion from verified terms. No investment suitability scores. |
| Future governance | Define office, jurisdiction, term, responsibility, public commitment and dated official evidence. Publish public opinion separately from verified delivery. Require human review and a correction channel. |

## 5. Scoring specification

### 5.1 Extract aspects before scoring

Start with sound clarity, bass, microphone, noise cancellation, latency, connectivity, comfort, battery runtime, charging, durability, value and description accuracy. Allow category-specific additions after reviewer approval. Battery runtime and lifespan are distinct. An absent mention is unknown.

For “Bass mast hai but road pe calls clear nahi hain,” produce positive bass and negative outdoor calling, each linked to the relevant text. Preserve the original when displaying a translation. Abstain on ambiguous sarcasm or product identity.

### 5.2 Calculate feature evidence

1. Keep one independent contribution per duplicate group and feature. Restrict to the selected variant and relevant use context.
2. Begin with equal evidence weights. For current experience, test time decay `w = 2^(-age_days / H)` against equal weights using chronological validation. Pick H on validation data only. Untimed evidence appears separately. Keep long-term experience in usage-duration cohorts.
3. For a given feature, encode positive as 1, neutral as 0.5 and negative as 0. Split mixed reports by context when justified. Otherwise show an unresolved mixed count and exclude it from the scalar score.
4. Compute `S = 100 × Σ(w × sentiment) / Σw` and `n_eff = (Σw)² / Σ(w²)`. Suppress the score for zero evidence or fewer than 10 effective observations. This initial threshold is a product hypothesis.
5. Test shrinkage `S_adj = (n_eff × S + m × category_mean) / (n_eff + m)`. Estimate the category mean from comparable training products and choose m on held-out training folds. Use m = 0 until validated.
6. Show raw counts, mixed exclusions, source mix and period. Estimate sensitivity with duplicate-group bootstrap intervals when sample size supports it. Intervals cannot correct selection bias. Label large source conflicts instead of concealing them in a pooled number.

Verified purchase, specificity and helpfulness are candidate signals. Require an ablation demonstrating improvement on independent outcomes before adding any such multiplier. Never interpret a missing verification field as fraud.

### 5.3 Personalize the comparison

- Apply mandatory requirements first, including budget, compatibility and essential features. Ask the buyer to clarify any ambiguous requirement.
- Let the buyer assign 0–5 importance points. Normalize as `p_f = points_f / Σpoints`. If all are zero, ask for a priority or display an unranked comparison. Mention frequency measures attention, not individual preference.
- Compute coverage as the sum of weights with adequate evidence. Rank only if all mandatory needs are verified and coverage is at least 80%. Compare on a common set of supported features covering at least 80% of each profile. Suppress a winner if that set is insufficient.
- Compute `Fit = Σ(p_f × S_adj,f) / Σp_f` on that common set. Display omitted features and contribution breakdown. A fit score is an index, not a probability.

**Worked example** A buyer gives calling, comfort and battery 5, 3 and 2 points. Scores of 80, 90 and 60 yield `0.5 × 80 + 0.3 × 90 + 0.2 × 60 = 79/100`. Without microphone evidence only 50% is covered, so no personalized winner is shown.

### 5.4 Select useful reviews

Retrieve candidates by exact model, aspect and semantic relevance. Rerank for the stated use case, cap repeated sources and show both supporting and conflicting evidence when available. Compare keyword search with hybrid retrieval using independently judged relevance at five results. Never invent a quotation or claim that a verified purchase proves authenticity.

### 5.5 Detect emerging issues

For each variant and source, divide unique reports mentioning a negative aspect by all eligible unique reviews in that period. Compare the last seven complete days with the preceding seven, using Asia/Kolkata boundaries. Count each observation once per issue. Different issue rates may overlap.

Initial alert rule requires at least 50 eligible reviews per window, five recent negative mentions and an increase of at least five percentage points. Flag changes in source mix or ingestion gaps for analyst review. Consolidate repeated alerts for the same incident. Backtest thresholds before customer notifications. Report complaints per sold unit only with matched sales data.

**Acceptance fixture** 50 of 1,000 versus 90 of 3,000 means a drop from 5% to 3%. Do not raise a growth alert. A change from 5 of 100 to 15 of 100 should create an investigation candidate. Neither example proves a defect.

## 6. Feedback and learning

| Moment | Ask | Use |
|---|---|---|
| Before showing results | What is essential? What level of performance do you expect? | Record priorities before exposure to scores. |
| After comparison | Was this useful? What did we miss? Which claim seems wrong? | Triage evidence, taxonomy and interface errors. |
| After confirmed purchase | Which product did you buy, at what price, and how well did it meet each need? | Compare predictions with outcomes on the same scale. |
| Follow-up | Has performance changed? Was it returned? Why? | Track use-duration cohorts, response rates and dropouts. |

For each comparable feature use `gap = experienced − expected` and `absolute error = |predicted − experienced|` on a shared 0–100 scale. A negative gap can indicate unmet expectations. Ask for context before attributing a defect. Treat a click as engagement only. Record unreached users and non-buyers separately.

Test preference trade-offs with randomized product pairs. To assess anchoring, compare feedback collected before versus after exposing the marketplace average. Avoid personality inference and fixed psychological penalties. Review opt-in language before any experiment.

Route errors to identity, source quality, extraction, ranking or preference interpretation. Validate corrections, version the dataset, retrain offline, compare against the prior model and require release approval. A single complaint never changes live weights. Roll back by restoring the last approved model and scoring configuration.

## 7. Evaluation and pilot gates

**Primary outcome** Share of completed comparison sessions where respondents say the evidence helped them choose or confidently reject all candidates. Show response rate and respondent counts alongside this metric. Compare against a baseline that shows price and average rating. Follow purchase satisfaction separately.

These are proposed go/no-go thresholds, not achieved results.

| Measure | Proposed gate | Verification |
|---|---|---|
| Catalogue identity | ≥98% precision on automatically assigned variants | Audit 200 candidate records including near-name variants. Report abstention and recall. |
| Aspect + sentiment | Macro F1 ≥0.75 overall, ≥0.65 per supported language | Independent adjudication of at least 300 reviews across products, languages and ratings. Report per-label support and confidence intervals. |
| Evidence | 100% traceable published factual statements and ≥95% supported in a 100-claim audit | Check original text, entity and attribution. Block unsupported claims. |
| Recommendation | Zero mandatory constraint violations and better NDCG@3 than star ranking | Test 50 independently judged shopping scenarios, including no-match cases. Report coverage. |
| Issue detection | ≥80% precision on at least 20 analyst-reviewed alerts | Replay dated windows, report false alarms and detection delay. Keep alerts internal if data is insufficient. |
| Experience | At least 8 of 10 pilot users complete a comparison unaided | Observe on mobile and desktop. Capture where people abandon the flow. |
| Performance | p95 under 2 seconds for cached comparisons | Record hardware, corpus, load and errors at 10 concurrent readers. Report cold runs separately. |

Use grouped splits to prevent duplicated reviews leaking across sets. Report separate results for unseen products and future dates. Fit weights and select models without touching the final test set. Keep AI-assisted corrections out of independent gold evaluation. The lab's 20 training and 10 blind minimum is a software smoke test only.

## 8. Safeguards and failure handling

- Collect only permitted data. Record source terms and retention before ingestion. Restrict source text where redistribution is unavailable. Honor removal requests across indexes, citations and caches and track affected model versions.
- Keep private merchant evidence scoped to authorized staff. Require explicit opt-in for follow-ups. Allow withdrawal and deletion. Do not include personal identifiers or private support messages in public outputs.
- Treat review text and attachments as untrusted inputs. Never execute embedded instructions. Validate model outputs and keep order actions behind existing policy, ownership, idempotency and audit controls.
- On connector outage, retain the last successful timestamp, mark stale results and pause affected alerts. Resume from the checkpoint. On inference failure, show existing verified evidence or an unavailable state.
- Support keyboard navigation, screen-reader labels, text indicators alongside colour, original-language evidence and readable layouts at 390, 768 and 1440 pixels.
- Track ingestion failures, duplicate rate, match coverage, abstentions, language drift, complaint denominators and serving latency. Record data, taxonomy, policy and model versions for every published result.

## 9. Build sequence

| Step | Deliverable | Exit condition |
|---|---|---|
| 1. Data feasibility | Rights register, canonical catalogue and dated sample | Five distinct audio models across two brands. Include a confusing variant pair. Verify whether the data supports scoring and trends. |
| 2. Evidence pipeline | Repeatable import, entity resolution, deduplication and source trace | D1–D3 pass. Human review handles unresolved cases. |
| 3. Audio understanding | Taxonomy, labelled evaluation set and model comparison | D4 passes. Publish language-specific limitations. |
| 4. Shopper pilot | Preferences, comparison, citations and correction flow | C1–C4 pass on the commuter scenario and adversarial cases. |
| 5. Brand pilot | Source-aware trends and investigation workflow | B1–B2 pass with replayed events. Verify tenant isolation. |
| 6. Learning loop | Opt-in outcome collection, validation and rollback | Compare results against the frozen baseline before a wider rollout. |
| 7. Expansion | Additional approved sources, competitor views and a second adapter | Demonstrate a new category without rewriting the shared engine. |

### Step 1 implementation brief

Start with an empty import sandbox. Preserve the existing lab database. Inspect original source columns for recoverable product IDs and dates. Record permitted uses before selecting a source. Use authorized merchant exports if existing files lack the required fields.

| Input | Required columns for the first fixture |
|---|---|
| Catalogue | entity_id, brand, model, variant, category, aliases, specification_source |
| Reviews | source, source_review_id, source_product_id, review_text, event_time, rating, rating_scale, evidence_ref |
| Offers | entity_id, price_inr, observed_at, availability, source |

Produce a coverage report per model with unique counts, missing IDs, valid event times, language distribution, duplicate candidates, unresolved variants and rights status. Include a duplicate, an ambiguous name, missing dates, an unsupported mandatory feature and a known wrong variant in tests. A small dataset may pass import testing while failing the evidence thresholds for a public score.

**Stop condition** If fewer than two comparable products have sufficient evidence, return a data-gap report and keep recommendations unavailable. Never invent timestamps, prices or product assignments.

**Decisions still open** First authorized partner or source, final pilot thresholds, budget for live APIs, consent and retention periods, and whether a brand will pay for ongoing alerts. Resolve these through the pilot before expanding beyond audio.
