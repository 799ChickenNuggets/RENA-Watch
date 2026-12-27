# Data dictionary

**A period, an enterprise, a notice, a supplier–award line, a bid, a modified contract and a payment are distinct units.** Use strings for identifiers. Preserve leading zeros, accents and original spelling. All dates in the analytic window are inclusive Québec civil dates unless a field explicitly uses an exclusive bound. Receipts and logs use timestamps. Null means missing or unresolved, never false or zero by default.

## Public tables

All 27 CSVs under [reports/data](../reports/data) have UTF-8 headers. Each has a same-name array in [aggregate.json](../reports/data/aggregate.json). Empty CSV fields correspond to missing values. Use decimal arithmetic for cross-footing money. CAD quantities can carry more than two places in the source. Amounts refer to reported fields unless specifically described as stress calculations.

| Table | Grain | Fields and meaning |
|---|---|---|
| `history` | Coverage layer | `periods_` is the count of distinct starts, `identified` distinct NEQs, `missing_` periods without NEQ |
| `snapshots` | Canonical register date `dt` | `partial` indicates a positive-only source, `n` observed rows |
| `stock` | March year-end | `official` AMP stock, `reconstructed` absence-capped, `live` latest file projected back, `observed` requires sighting through date, `broad` nominal schedule |
| `status` | Calendar entry year | Register-only starts in the window, ever provisional, observed gap, early complete absence. Flags may overlap |
| `year`, `sector`, `access`, `tags` | Award year, procurement category, first **buyer** postal character, or title tag | `n` active lines, `explicit` NEQ present, `supported` includes corroborated IDs, `with_date` additional date field, `priced` amount given, `cad` known sum, `stress` alternative sum, `retained` lines surviving that test, `repeated` roster filter hits. Tags overlap |
| `actors` | Purchasing unit class | Units, lines, identifiers, priced rows, known totals, population anchors and units with several source codes. Geography reflects administrative address |
| `coverage` | Award year | Distinct notices, supplier keys, presence of support, price, start and end, divergent contract dates and ID changes. Distinct counts do not add across years |
| `events` | Calendar year by event | `screened` award dates, `deadlines` closing days, `amendments` dated changes. A notice may have several clocks |
| `lenses` | Alternative aggregation | `n` retained keys, `priced` covered subset, `cad` subtotal, `direct_lines` direct hits, `change_lines` underlying amended contracts |
| `method` | Identity method | Lines by final route. Name-only candidate sets remain unconfirmed |
| `graph` | Relationship type | Selected documentary pairs and distinct recipient identifiers within category. Direction is analytical |
| `retrieval` | Retrieval method | Curated family tests and target families found at ranks 5, 10 and 30 |
| `validation` | Identity comparator | `unit_count` blocked pairs, `positives` source agreements, `n` predicted, `tp` true agreements, `fp` disagreements, `missed` false negatives |
| `totals` | One audit record | [Exact metric definitions](../src/rena_watch/aggregate.py) in the `metrics` mapping. `ends` and `after60` refer to different filters. `broad` here is the combined monetary stress with rosters. `related` counts linked keys before case review |

### Ten statistical tables

Each suffix occurs with `primary_` for the earlier frozen comparison and `expanded_` for the history after further court checks. `horizon` is follow-up days. `n` counts retained pairs. Differences are listed minus control. Unless specified, `any` is a proportion on [0,1], contract and buyer counts are per firm, and known money is CAD. An outcome after entry can occur during relief or after exit.

| Suffix | Reading |
|---|---|
| `all` | First entries with sufficient observation and numbers with pre- or post-business, before matching |
| `estimates` | Mean group levels, paired mean and median differences, pair bootstrap limits, sign permutation p and BH q |
| `path` | Event-day bins `lo` through `hi`, contract counts per firm and paired estimates |
| `pretrend` | Older and recent gaps, their change, interval and adjusted test, by comparison style |
| `sensitivity` | Variant, windows, sample, counts, mean levels and any-award differences |

## Local analytical layers

Names below describe the privately reconstructed schema, with no case data included. Tables are in `rena_watch.duckdb` and selected exports. Read using [DuckDB](https://duckdb.org/) in read-only mode. Views prefixed `v_` can be temporary views attached to local Parquet partitions during a run.

| Layer | Key files or tables | Intended use |
|---|---|---|
| 01 raw sources | Digest-indexed exports, public records, research annotations and retrieval receipts | Unaltered bytes when accessible. Transcription, annotation and conversion are identified separately |
| 02 normalized data | `seao` partitions, `req_*` tables, `documents` | Original release, award, bid and change versions. Document index, pages, OCR audit, retrieval and semantic scores |
| 03 entity resolution | `identity_parties`, `name_candidates`, `anchors_names`, `masked_id_predictions` | Reported, resolved and alternative identity methods. Alias `valid_from` and `valid_until` differ from `first_seen` and `last_seen` |
| 04 temporal eligibility | `periods`, `study_periods`, `all_history`, `historical_intervals`, `historical_awards` | Raw-derived starts, in-window snapshot-only periods, expanded history, expanded in-window screen, linked awarded keys |
| 05 contract lifecycles | `contracts`, `scope`, `ledger`, `bids`, `change_log` | Revised release spine, active window, reconciled identity, deduplicated bidder and change evidence |
| 06 relationship graph | Registry and alias edges, dated documentation, `expanded/neighbourhood.graphml` | A link, direction, effective basis, time known, evidence, uncertainty and bounded neighbourhood |
| 07 candidate findings | `direct_flags`, `reviewed_bid_events`, `change_flags`, `continuing`, `event_crosswalk` | Candidate-level screens only. Check overlap before any addition |
| 08 validated findings | Structured readings, challenges, sources, ranks, supporting records | Includes excluded hypotheses, official controls, unresolved matters and records drafts. Restricted to private review |
| 09 research outputs | `aggregate`, `statistics`, `diagnostics`, `accounting` | Staged results. Only a reviewed subset of this layer is in the public package |

### Key fields

- `src`, `member`, `row_no` identify the original resource, member and parsed row. `ocid` identifies the process, `seao` its public reference and `reference` the issuer’s separate number. `raw_id` is the version-aware instrument key. Avoid joining on title alone.
- `neq` is the source identifier. `resolved` includes accepted structured bridges. `method_id` and `supplier_key` separate method from the reporting denominator. A string-only key can merge unrelated firms.
- `period_id` combines the identity key and start. `listed` is the start used. `screen_end` is the last candidate date after clipping, `scheduled_end` a reported expiry, `actual_termination` reserved for evidence. `next_full` is an observation date. `first_definitive` and `last_provisional` are observations. `stop_exclusive` is the first day excluded by a documentary overlay.
- `award_on`, `signed_field`, `pub_start`, `close_day`, `changed_on`, `begins` and `ending` are distinct reported dates. `day_60` is arithmetic. `after_60` is the first subsequent day where recorded as a date. Exemptions, time computation and legal effect are evaluated separately.
- `amount` on the ledger is the original award field. `total_amount` and `contract_amount` are separate source measures. `bid_amount` is an offer. Change amounts and closeout fields refer to different scopes. `admissible` and `conform` may be empty depending on the disclosure regime.
- A claim has a document ID, topic, locator, publication and event dates when available, source excerpt, claim and limit. Confidence describes the extraction, not truth. A decision document can address a representation in an earlier procedure. Never assign the decision date to that representation.

### External lookup tables

[Legal rules](../legal_rules.csv) use inclusive, study-clipped applicability dates and identify buyer, transaction, supplier, exception, deadline, required evidence and source. [Archive metadata](../benchmark/archive_sources.csv) distinguish retrieval capture time, embedded date, partial file and canonical date. [Procurement resources](../benchmark/register_procurement_sources.csv) distinguish reported size, observed bytes and SHA-256. [Validation folds](../benchmark/snapshot_holdouts.csv) use one masked file date per fold.
