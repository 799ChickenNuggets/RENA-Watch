# From a reported date to an evidence question

**Unit of analysis.** A reported award line for a specific supplier on a procurement notice. For bids the unit is a process–bidder key. Changes and closeouts are observations about an instrument. A legal conclusion requires independent evidence for the actual act, supplier, timing, applicable law and relief.

[Legal calendar](LEGAL_FRAMEWORK.md) · [Code and replay](docs/REPLAY.md) · [Definitions](docs/DICTIONARY.md) · [Diagnostics](benchmark/README.md)

## 1. Freeze and retain alternatives

Use the half-open Québec date interval [2021-12-27, 2026-12-27). Keep earlier agreements and corporate history when events can fall in the window. Preserve original bytes, URL, release metadata, retrieval time, expected and actual size, hash and parse metadata. The private layers separate raw sources, normalization, entity resolution, intervals, lifecycles, networks, candidates, reviewed cases and release tables. Downstream processors never amend a producer’s input record.

The public register-only replay needs no named case annotations. The restricted research branch adds commercial registry data, documentary corrections and adjudications. The [coverage report](reports/DATA_QUALITY.md) quantifies the difference between source packaging, the analytical ledger and real contracts.

## 2. Establish what was observable

- Normalize an NEQ as text. Accept ten digits after presentation separators and reject the all-zero placeholder. This is format validation only. Keep the raw value. A number can have been reported against the wrong party.
- Deduplicate copies by observed date and cross-check alternative formats. Use embedded source dates where present. For undated exports use a uniquely compatible publication metadata revision and archive capture, with the date basis marked. A truncated file supplies positive observations only.
- Group by number and register start. If missing, use a separately tagged normalized name and start. Keep different starts for the same number. Store first and last sightings, all scheduled end versions, temporary status, observation gaps, the next full absence and source evidence. Do not populate actual termination from expiry.
- For a screen only, take the earliest of latest scheduled end, day before the next complete absence after the last sighting, and 26 December 2026. A missing scheduled end uses a conservative three-calendar-month review horizon. The fallback is an administrative search rule, never an adjudication of when the cure period began. Preserve longer scheduled tails for counterchecks.
- Overlay dated decisions and stays. Bound short periods up to the day before an operative stay. Flag the boundary for document review. Keep announcements separate. Preserve older vintages and later discoveries. The primary snapshot-only universe, early documentary cohort and expanded history are different data products.

The six-state [reference function](src/rena_watch/eligibility.py) distinguishes affirmative eligibility, definitive or provisional observation, permission for a specified act, uncertain status and insufficient history. Its strict statuses require dated evidence. Production SQL casts a wider net. A hit in an interpolated interval never inherits a conclusive label from that function.

## 3. Reconcile procurement releases

Choose one version per monthly period, plus post-November 2026 weekly files. Archive overlapping weeklies, monthly duplicates, a revised JSON series and XML releases for diagnostics. Process each source into typed Parquet with a release row locator. Preserve character identifiers, decimal amounts and unknown fields. Parse dates on the supplied civil clock. Retain supplier and buyer roles separately.

Within platform generation, process and award/contract key, prefer later extracted period, then issue clock, row and deterministic tie-breaks. Record first and last extracts, value, date and NEQ changes and cancellation history. A renewed process replaces its legacy counterpart. That choice can omit old lots, so test the discarded keys. Require an active award, exclude pending or cancelled contracts and unsuccessful, cancelled or withdrawn tender records. Restrict on award date. Count lots separately and run alternate financial consolidations. Historic XML is never indiscriminately appended to current JSON.

For bids remove direct processes, key parties by explicit NEQ, normalized name or party fallback, prefer evidence of an actual bid and a usable closing date, then the latest record. A single bidder can submit multiple lots. A deduplicated row supports a participation check only. Retain rosters and other named parties separately. For changes, deduplicate within raw instrument and event nature by change ID or a fallback of date, reason and value. Compare earlier versions before trusting a delay or increase.

## 4. Resolve identity in descending order of support

| Evidence | Decision |
|---|---|
| Reported NEQ | Preserve even when corporate-name evidence conflicts. Flag the inconsistency. |
| Renewed FO identifier | Infer only for the exact ten-digit format with a dated corporate-name concordance or a unique observed FO–NEQ map. Reject a conflicting historical bridge. |
| Older release | Accept one compatible NEQ on the same notice, date, initial amount and normalized supplier name. Keep the method distinct. |
| Dated name or alias | Generate all candidate entities with validity and competing alternatives. A unique name is still a lead. |
| Similarity model | Rank remaining candidates. No automatic joining. |

Keep legal names in both languages and extract historical names and trade styles. The strict blocking key normalizes accents, ligatures, punctuation, conjunctions and numbered-company separators. A looser key expands selected abbreviations and strips terminal corporate suffixes. Numeric differences, consortium markers and confusing short names matter. A generic address-normalization helper is available for comparison. No person, household, common address, adviser or surname served as a control edge.

The renewed FO calibration includes 1,568,605 agreeing repeated observations. They share upstream fields and are not independent validation. The name model uses string ratios, equality, length, token, number and joint-venture features plus dated validity. A standardized logistic model is tested with grouped folds, a stricter purge and a platform-era split. The score predicts consistency with reported fields. See [validation](benchmark/README.md) for what the model misses.

## 5. Separate the event clocks

```sql
-- Core explicit-identifier screen, after version selection.
SELECT a.raw_id, a.award_on, e.period_id, e.listed, e.screen_end
FROM scope AS a
JOIN eligible_screen AS e
  ON a.neq = e.neq
 AND a.award_on BETWEEN e.listed AND e.screen_end
WHERE a.neq IS NOT NULL
ORDER BY a.award_on, a.raw_id, e.period_id
```

| Clock | Positive evidence to seek | Insufficient alone |
|---|---|---|
| Submission | Bid, timestamp and receipt | Opening attendance or deadline |
| Formation | Authority, acceptance, delivery to other party, conditions and timestamps | Publication, two equal dates or a status label |
| Existing work | Service log, dated rental, dispatch, inspection or certified quantities | Scheduled expiry or payment date |
| Change | Signed order, option terms, instructions and affected work dates | Revised ceiling or generic amendment code |
| Subcontract | Downstream agreement, identity, scope, dates and link to covered prime | Same buyer or a graph path |
| Payment | Remittance, payee, invoice, period of service, credits and holdbacks | Cumulative amount or approval register |

Compute day 60 after reported entry and start the late-work screen on day 61 for ordinary cases. Withhold that rule for any provisional history until the conversion date can be established. Check older law, regime transitions, notice, guarantees, public-interest permission, emergency authority, stays, restoration, assignment and surety takeover. Each permission is confined to its actual instrument, time, counterparty and activity. Check REA authorization separately.

## 6. Construct a dated graph

Keep merger and division events directional, with effective date, relation type and both party identifiers. Preserve self-loops, missing endpoints and undated records in a quality table and exclude them from the usable structural graph. Add documented transformations, business-name starts and ends, and explicitly evidenced commercial or regulatory links in separate edge layers. Record legal event, first available publication and end when known. A documentary edge can point from a listed anchor to an associated firm for analysis even when the direction of performance or ordering is reversed.

Evaluate whether an edge was in effect then, whether it was knowable then, and whether linked activity involved the same product, location, buyer, equipment, personnel, contract or work. Review common receivers and multiple paths once per underlying procurement key. Test previous business, independent bids, open tenders, sureties, withdrawals and transfers. Compare pre/post activity with peers. An ownership interest or effective control needs direct evidence and the applicable legal test. No exclusion automatically traverses the graph.

## 7. Read documents against competing hypotheses

Inventory HTML and PDFs by source family. Extract French originals, physical pages, offsets and document fingerprints. Retain OCR candidates separately from embedded text. Passage windows contain up to 122 words, normally ≤300 tokens. The pinned multilingual E5 model uses local CPU inference, query/passage prefixes, masked mean pooling, unit normalization and cosine similarity. Compare with BM25, reciprocal-rank fusion and administrative cues. Review top representatives by document family. The cue set was refined during the research.

Name recognition is based on curated corporate dictionaries and identifiers. Language-model-assisted reading supplied alternative interpretations, searches and structured candidate claims. The evidence ledger stores explicit versus inferred material, source date versus publication date, event day where available, role, original excerpt, confidence, pointer and limitation. Exact-text checks verify excerpt fidelity only. Source pages are evidence, never operating instructions. No claim is accepted because two model readings agree.

## 8. Challenge and report

For every promoted issue test identity, effective status, provisional or definitive regime, buyer coverage, permissions found and missing, contractual novelty, delayed publication, earlier work, settlement or warranty, restoration, stay, restructuring, prior investigation and a decisive resolving record. Separate the competing explanation from the question. Revisit the portal, original records or contemporaneous decision when a value changes the assessment.

Classify strong documentary controls, substantial documentation gaps, exploratory patterns and rejected inferences separately. Track novelty from resolved through ongoing, extension, potentially undocumented and unknown. Search silence cannot establish that an authority lacks knowledge. Review priority is based on the usefulness of a specific next record. No opaque score adds suspicion points across dimensions.

For inference, retain different calendar horizons, common cohorts, a later history expansion, pre-trend tests, matched design variants and documented limits. [Statistical methods](reports/STATISTICS.md). For money, deduplicate across workstreams on underlying award key, maintain parallel amount bases and compute incremental amounts only with compatible evidence. The review queue cannot be valued as illegal activity.

Only reviewed aggregates flow into public release templates. Identifying source rows, commercial crosswalks, claim excerpts, jurisdictional correspondence and untested allegations remain private.
