# Do debarred contractors continue receiving public business?

### A five-year analysis of Québec procurement and corporate networks

**Research draft · 27 December 2026**  
Observation from 27 December 2021 to 26 December 2026 inclusive · Québec civil time · All monetary amounts in Canadian dollars

[Data and charts](dashboard.html) · [Identification strategy](../METHODOLOGY.md) · [Statistical appendix](STATISTICS.md) · [Validation](../benchmark/README.md) · [Code and reproduction](../docs/REPLAY.md)

## Abstract

**Confirmed instances exist in the official record.** In one, an earlier equipment rental continued beyond the applicable deadline. In another, a public contractor awarded subcontracts to an ineligible enterprise. Neither conduct is adequately captured by looking for new awards under the excluded enterprise’s own identifier.

We reconstructed 3,982 exclusion periods intersecting the study window and screened 326,299 active award lines. Five lines involving three supplier identifiers carried award dates inside candidate periods, for $594,429.10 in original reported amounts. Twelve tender deadlines and eleven modifications of earlier contracts also merited date checks. **The additional screening did not establish a new prohibited contract, intentional false statement or fraud.** Three of the five lines depend on one archived register date. The time of bid receipt, legal effect of an agreement, valid exceptions and identity after a merger cannot be recovered reliably from the bulk files alone.

A small matched group had substantially less reported business after entry than its peers. Divergence before entry defeats a causal interpretation. A public monitoring program would benefit first from a versioned register, dated permissions and linked subcontract records.

## 1. What would count as evidence?

The project asked whether public business reached an ineligible legal person directly, through an earlier instrument or through a subsequent relationship. Four distinct observations can all be true of one procurement.

| Observation | Evidence needed to go further |
|---|---|
| A notice reports an award during a possible restriction | Exact legal person, effective status, acceptance or signature bringing the agreement into force, permission |
| A bidder appears in opening results | Original receipt and replacement history, qualification rules and status then in force |
| An end date or cumulative amount arrives late | Dated delivery or use, termination, assignment, covered services and extension authority |
| A related enterprise wins public work | A contemporaneous relationship, actual allocation of work, direction of control and evidence about that transaction |

Public reporting is asymmetric. A prime award is often visible. A subcontract, service log, declaration attachment or exceptional permission may sit only in an administrative file. Failure to find a public document is a limitation on the inference.

### Legal model

Under the [LCOP](https://www.legisquebec.gouv.qc.ca/fr/document/lc/C-65.1), a new bid, a contract, a subcontract and continued performance raise different questions. The 60-day rule for qualifying existing work does not supply a general grace period for new commitments. Sections 25.0.2 and 25.0.3 have different functions. A provisional entry changes the existing-work analysis. The separate requirement to hold a contracting authorization has its own scope, thresholds, transitions and remedies.

We used the rules in force at each act, including former provisions before 2 June 2022, the provisional regime from 2 December 2022 and the municipal change on 1 April 2026, subject to transition. We treated an emergency procedure and a specific dispensation from restrictions separately. A same-date award requires evidence about effective time and the operative legal rule. [Historical sources, scope and provisions](../LEGAL_FRAMEWORK.md) · [126 machine-readable rules](../legal_rules.csv)

## 2. Data and identification

### 2.1 Recover the missing population

The final RENA file alone contains 1,687 rows. Reversing its listed dates yields 115 entries on 31 March 2022. The AMP reported 2,214. A reconstruction using dated observations yields 2,211. The register reconstruction comes within five entries of all five annual in-window stocks. Membership errors can cancel. [AMP 2021–22, p. 39](https://www.amp.quebec/sites/default/files/2024-09/rapport_annuel_amp_2021-2022_web.pdf#page=39) · [All annual sources](DATA_QUALITY.md)

We retained 46,371 observations over 26 dates. Eight partial dates supply positive evidence only. A period starts at a reported effective date. Its candidate end respects subsequent revisions and a first complete non-observation. This is a conservative search rule for the upper end of an uncertain period, subject to false negatives from omissions. A last observation or planned end cannot certify a reinstatement date. We added five short periods from decisions and court records, separately preserving the narrower register-only reconstruction.

Of 4,071 periods in all available history, 3,982 intersect the window and correspond to 3,958 distinct identified enterprises plus six periods lacking a usable identifier. The latest file omits 57.4% of these distinct identified enterprises. In the [staffing benchmark](../benchmark/README.md), none of six initial entry dates equals the common AMP announcement date. Two short intervals had to be reconstructed around court relief.

### 2.2 Resolve awards, suppliers and clocks

We acquired all 449 resources in the snapshot of the Québec SEAO catalog, preserving revisions and duplicate filenames under distinct keys. We chose one version per award key. Overlapping XML, other JSON editions and earlier records test revisions and coverage without being added to the main denominator. The award window ends six days after the latest regular weekly extract. [Acquisition and licenses](../DATA_SOURCES.md) · [Reconciliation](DATA_QUALITY.md)

The ledger has 271,850 notices, 48,479 operational supplier keys and 36,405 supported corporate identifiers. The first supplier count mixes normalized names and IDs and can split or combine entities. In 278,593 lines the NEQ was explicit. Another 23,278 had structured support from a renewed identifier or a compatible earlier release. Time-bounded trade names and normalized strings generated competing candidates. We accepted **zero** probabilistic joins. Neither a shared office nor a common surname supports a control edge.

A versioned SQL join compared separate dates for awards, bid closings, expenses, amendments and closeouts to the same period table. The main award screen requires an explicit NEQ and a reported award date. We also tested alternative release priority, schedule-only intervals, first issue and package dates, corrections, missing deadlines, sign-date fields and XML-only records. [SQL and edge definitions](../METHODOLOGY.md)

### 2.3 Read documents and try to disprove the result

Searches combined sources in French and English, legal and corporate identifiers, administrative phrases, OCR, lexical ranking and multilingual embeddings. A language model helped identify claims, propose alternative explanations and compare dates. We kept original excerpts, source locators, the distinction between an explicit claim and an inference, and unanswered questions in a separate evidence store. Independent review passes challenged the strongest records. Agreement among model runs contributes no evidentiary weight.

Retrieval quality was measured on 26 curated topic–family targets. At depth 30, dense retrieval recovered 3, BM25 recovered 13 and assisted administrative queries recovered 24. The last queries benefited from prior reading. The defensible conclusion is that exact legal terminology and primary-source inspection added material information here. No unbiased estimate of incremental AI effect follows. [Results and controls](../benchmark/README.md)

## 3. Results

### 3.1 New awards and bids

| Screen | Count | Interpretation |
|---|---:|---|
| Explicit NEQ matches, irrespective of sequence | 959 | A listed enterprise can have extensive lawful business before entry |
| Adding compatible structured identifiers | 991 | Broader crosswalk over 80 enterprise numbers |
| Award dates inside candidate intervals | 5 | Three supplier identifiers, four buying units |
| Earlier awards with issue-field dates inside | 7 | All precede entry on the award clock. Included in 50 package-date overlaps |
| Bid deadlines inside | 12 | One also appears as a direct award. Receipt time unresolved |
| Modifications inside | 11 | Four earlier contracts, eight modifications after the simple day-60 marker |
| Terminal rows remaining after date filters | 57 | Of these, 29 change end or cumulative amount across versions |

The five award lines comprise one same-day record, one record affected by corporate succession and three dependent on an archival gap. The latest register alone yields one. Requiring a second contract date also retains one. The two restrictions answer different questions. The legal denominator of conclusively forbidden transactions remains unknown.

A losing bidder can be relevant. Two further non-winning invitation offers lacked a deadline. One municipal resolution gave a date before entry for the winning offer. We assigned neither losing offer a proxy date. A zero in a data export, a blank eligibility flag and a formally rejected bid carry different meanings.

### 3.2 Performance and subcontracts

**The strongest positive tests are documentary.**

- In its [November 2026 order, pp. 1–4](https://www.amp.quebec/sites/default/files/2026-11/ordonnance-2026-07-mcgill.pdf), the AMP found continued equipment rental beyond the applicable period. A later project transfer had the appearance of a new award. The earlier origin, a missing prime identifier and a later correction explain why a new-award join fails. The order and its compliance deadline are distinct from proof of completed corrective action.
- A [July 2026 AMP decision](https://www.amp.quebec/decisions/exclusions/les-entreprises-geniam) records public subcontracts awarded to an ineligible enterprise. It does not allocate those subcontracts to every prime award in the relevant portfolio. We declined to assign the entire portfolio to the excluded supplier.
- A [Montréal inspector general report, pp. 10–16](https://www.bigmtl.ca/wp-content/uploads/2026/09/20260921-ssl-9542-0998-rapport-public-1.pdf#page=10) documents continuity across entities, a subcontract and invoices. The successor’s own restriction began later. The report’s invoice-supported minimum of $1,463,842.28 for that subcontract cannot be converted into payments during the successor’s own restriction or added to the prime contract.

The negative checks matter just as much. A dated municipal permission allowed limited continuation. An explicit termination note preceded the recorded closeout. A separate municipal resolution and replacement record contradicted a later option narrative. A court stay split a period that an announcement-based model would have treated as continuous. [Control matrix and sources](../benchmark/README.md)

### 3.3 Networks, declarations and purchasing controls

Ten selected regulatory relationships included seven continuity edges. A documented relationship can be real even when the linked award predates public evidence of the relationship. In one panel all 64 award keys preceded the first-document field. A purported increase from 20 to 57 lines shrank to 38 post-entry lines after grouping repeated prices. We found no independently established new concealed-control arrangement. The data cannot exclude one.

We examined 35 selected declaration-related passages. Of six exact procurement-reference patterns reviewed, one linked to a structured bid. Omitted bidders, references to another process and allegations about earlier conduct limit independent verification. No newly obtained signed eligibility declaration was conclusively contradicted at its operative date.

The five direct lines involve four buyer–supplier pairs across 1,823 normalized buying units. One pair recurs. We found no basis to infer repeated proven breaches by a buyer. Volume, industry, region, local population, reporting completeness and institutional responsibility limit comparisons. A current federal listing for a Québec-listed supplier had distinct dates. No blanket cross-jurisdiction effect was applied.

### 3.4 Accounting reconciliation

| Measure | CAD | Reading |
|---|---:|---|
| Original known award fields | 232,694,088,527.69 | 320,985 valued lines, 5,314 unknown |
| Combined grouping and anomaly stress | 220,865,560,320.03 | Alternative aggregation, no imputation |
| Explicit identity match, all sequences | 765,841,004.11 | Most activity outside the candidate intervals |
| Five direct award fields | 594,429.10 | Included in the preceding line |
| Four earlier originals later modified | 4,592,120.00 | Separate from the five direct originals |
| Nine distinct originals across those two screens | 5,186,549.10 | Bookkeeping check only |

The five rows require different checks on contract formation, identity after merger or the interval between register observations. The four earlier prices precede their corresponding periods. None of the totals estimates affected work. Unit prices, estimated ceilings, multiple awardees, options, taxes, migrated identifiers and a price that repeats an enterprise number materially affect the aggregate. Excluding that single identifier-like field moves the total by more than $1 billion. No corrected total is asserted. [Published accounting comparisons](data/lenses.csv)

We did not add changes, running balances, subcontract amounts or invoice references to award totals. The permitted share of a known authorization, the portion of a multi-year instrument performed under restriction and the amount of attributable prohibited payments in the new leads are **unidentified**. No defensible loss estimate or monetary confidence interval follows.

## 4. Before and after entry

We constructed two-year supplier profiles and greedily matched on industry, scale, geography, customer mix, recency, seasonality and age where available. Pairs share calendar windows. In the frozen 365-day panel, 1 of 34 listed suppliers and 18 of 34 peers received a reported award. The paired gap was −50.0 percentage points, with a 95% resampled-pair interval of −67.6 to −32.4. The expanded history yielded 2 of 36 and 19 of 36, a difference of −47.2 points [−66.7, −27.8].

**The comparison is descriptive.** Activity diverged before entry. The frozen matched set represents roughly 2% of mature entries, with future-dependent membership and missing individual histories. In the expanded sample, one post-entry award followed a stay and the other followed a complete non-observation. These outcomes measure reported business after a date. They cannot identify compliance, a treatment effect or evasion. [Pre-trends, rematching, multiplicity, power and sensitivity](STATISTICS.md)

## 5. What can be reproduced and what could change the result?

The [offline package](../README.md) regenerates the interactive report and checks the published numbers. A separate source build regenerates the core register, ledger and direct screen from pinned source files. A licensed local extension uses the dated crosswalk, curated material, documentary additions and private review. Only the aggregate product is distributed here. [Reproduction levels and actual costs](../docs/REPLAY.md)

Two tests illustrate the main uncertainty. Pooled masked-date register recall was 99.92% retrospectively and 94.42% using earlier observations alone. Yet three of the five award signals depend on one archive. A grouped similarity model flagged 57 true identifier agreements and five disagreements at the selected threshold. A simpler rule using dated exact features recovered 94 agreements with seven disagreements on the same candidate set. Neither task measures legal truth. [Validation](../benchmark/README.md)

A decisive next test would join the exact receipt or operative acceptance with a dated status extract, identify any authorization and its scope, then verify work or payment against dated records. For linked entities, trace the mandate, assignment, actual performing party and subcontract. Until those records are obtained, the highest-value use of these results is targeted verification and better public record design.

[Limits and non-identification](../LIMITATIONS.md) · [Monitoring recommendations](MONITORING.md) · [Publication boundaries](../RESPONSIBLE_DISCLOSURE.md)
