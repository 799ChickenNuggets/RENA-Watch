# Historical validation

**Accurate register counts can coexist with very fragile case counts.** The date-masked reconstruction missed 24 of 29,376 positive period observations. Remove one July 2022 file and three of the five direct signals disappear. We tested membership, entity linkage, retrieval and document interpretation separately. None of the scores estimates fraud-detection precision.

[Snapshot folds](snapshot_holdouts.csv) · [Results and definitions in code](../src/rena_watch/holdout.py) · [Numeric summary](holdouts.json) · [Synthetic edge cases](../tests/test_temporal.py)

## 1. Hide a complete register date

Hide every source observation on a target date. Reconstruct the surviving intervals with the same last-scheduled-end, first-full-absence and provisional fallback logic. The retrospective version may see both earlier and later dates. The past-only version sees dates strictly earlier than the target. Neither receives court overlays or names without an identifier. No target contents enter the prediction. Test all 18 complete dates and summarize the 14 within the study window.

The scoring unit is **NEQ × recorded start × target date**. Positives occur in the held-out file. For specificity, the finite universe is every numbered start ever observed with start on or before that date. A negative means this key was absent from that file. An organization can have multiple starts. The frame excludes never-observed starts and is known retrospectively, even for the past-only evaluation.

| Reconstruct using | True positive | Extra | Missed | True negative | Precision | Recall | FPR | Accuracy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Other dates | 29,352 | 48 | 24 | 22,376 | 99.84% | 99.92% | 0.214% | 99.86% |
| Earlier dates only | 27,737 | 38 | 1,639 | 22,386 | 99.86% | 94.42% | 0.169% | 96.76% |

All 24 retrospective misses lacked a sighting in any training date. Of the 1,639 past-only misses, 1,624 involved keys unavailable in earlier observations. Long spells observed many times dominate this pooled comparison. Dates are uneven and dependent. No independent-binomial error bars are appropriate. File presence cannot certify the legal status on intervening days.

**Recompute the award screen too.** Omitting each of 26 dates in turn gives three to six direct lines. Only two main lines survive all omissions. Three additional records appear under individual omissions that erase counterevidence. The latest file alone produces one line. These alternatives diagnose dependence on archival coverage. None supplies three additional findings. [Coverage](../reports/DATA_QUALITY.md)

## 2. April 2024 staffing benchmark

The [AMP announcement of 17 April](https://www.amp.quebec/communique/six-entreprises-main-oeuvre-independante-rena) identifies six staffing firms. It is an excellent test of a misleading event clock. A program assigning that day to all six would recover **zero of the six initial dates** used here. The underlying integrity reasons and any subsequent conduct must be evaluated separately.

| Public record | Reconstructed chronology | Screening consequence |
|---|---|---|
| AgrepPRO and Siloé | Entries 15 February 2024 | Do not delay the start to April |
| 9423-8714 Québec | 22 February 2024 | Same caution |
| 9272-4095 Québec | 16 April 2024 | One day matters at a boundary |
| 24/7 Expertise and 9159-2634 Québec | 16 April 2024, interim stay 19 April, continued 24 April, later register start 10 March 2025 | Split the history. Preserve the two short intervals and judicial relief |

The first four dates can be checked against [May 2024 archival XML](https://web.archive.org/web/20240520131957id_/https://rena.amp.quebec/rena/liste_xml.aspx) and [July 2024 archival JSON](https://web.archive.org/web/20240803210905id_/https://www.donneesquebec.ca/recherche/dataset/14d93d62-16bf-48da-ae4f-4be21a32e2ad/resource/c8843f2e-16ef-4dfe-a5e3-4b4089fc3f9e/download/rena.json). The court records the joint dates at [2024 QCCS 1445, paras. 11–14 and 64–73](https://www.canlii.org/fr/qc/qccs/doc/2024/2024qccs1445/2024qccs1445.pdf#page=3). See also the [AMP update](https://www.amp.quebec/actualites/le-retrait-de-247-expertise-en-soins-de-sante-inc-et-9159-2634-quebec-inc-du-rena-est-maintenu), [2025 QCCS 689, paras. 31–34](https://www.canlii.org/fr/qc/qccs/doc/2025/2025qccs689/2025qccs689.pdf#page=6) and [2025 QCCS 700](https://www.canlii.org/fr/qc/qccs/doc/2025/2025qccs700/2025qccs700.pdf). A stay suspends the effect tested. It is no general certificate of eligibility. The day of a judicial act may require the order’s precise time.

Three other documentary additions illustrate short intervals between observations. The first is 27 March–5 April 2023 before a [security supplier’s stay](https://www.amp.quebec/communiques/neptune-security-retiree-rena) and [later entry](https://www.amp.quebec/communique/neptune-security-rena). Two more run 16–20 November 2023 and 12–22 December 2024 under the dated decisions and subsequent orders. Check notification and removal timing before case use. [2023 QCCS 5104, paras. 9, 36–37](https://www.canlii.org/fr/qc/qccs/doc/2023/2023qccs5104/2023qccs5104.pdf#page=2) · [2024 QCCS 4892, paras. 1, 6, 36](https://www.canlii.org/fr/qc/qccs/doc/2024/2024qccs4892/2024qccs4892.pdf#page=2)

## 3. Difficult positive and negative controls

These controls were chosen for their documentary value. They can disprove a design assumption. They cannot estimate prevalence.

| Check | What an indiscriminate rule would do | Reference disposition |
|---|---|---|
| Existing rental | Treat a new project reference as a new award or miss the supplier without an explicit NEQ | AMP found continued performance. A duplicate notice was cancelled. The correction concerns one earlier agreement. [Order, pp. 1–4](https://www.amp.quebec/sites/default/files/2026-11/ordonnance-2026-07-mcgill.pdf) |
| Subcontract | Assign the prime’s entire portfolio to an excluded supplier | AMP identifies actual downstream contracting. No specific prime allocation follows. [Decision](https://www.amp.quebec/decisions/exclusions/les-entreprises-geniam) |
| Successor | Attribute all reported prices to the successor or backdate its own listing | A municipal investigation ties invoices and service continuity to a particular subcontract and dates. [BIG, pp. 10–16](https://www.bigmtl.ca/wp-content/uploads/2026/09/20260921-ssl-9542-0998-rapport-public-1.pdf#page=10) · [AMP](https://www.amp.quebec/decisions/exclusions/9542-0998-quebec-inc) |
| Authorization to continue | Infer no permission from no contemporaneous publication | MRC du Rocher-Percé obtained permission on 19 April 2022 through 23 July. The Gazette notice came 295 days after permission. [Notice 78909, printed p. 351](https://www.publicationsduquebec.gouv.qc.ca/fileadmin/gazette/pdf_encrypte/lois_reglements/2023F/78909.pdf) |
| Project completed before listing | Treat later closeout as a work log | An institutional report dates the project substantially earlier. It cannot alone certify the supplier’s last service day. [Institutional report, p. 21](https://www.cmaisonneuve.qc.ca/public/uploads/2025/09/rapport-institutionnel-2022-2023.pdf#page=21) |
| Termination vote and replacement | Accept an asserted sequence of options despite earlier primary records | Original term, termination and replacement decisions conflict with the later note. Flag data quality, seek the signed instrument. No adverse conclusion |
| Merger, old trade name or joint acquirers | Transfer status along each graph edge | Check the legal entity on the date and deduplicate paths. Similar labels and common destinations do not prove control |
| Provisional entry and early restoration | Apply day 61 universally or run every episode for five years | Suppress that clock for temporary status. Separate documented restoration, court relief and unexplained disappearance |
| Payment for earlier work | Assign work to a payment or disclosure day | Synthetic fixture. Actual service dates or certificates remain necessary. No validated population of dated cash payments was available |

A second control uses the AMP’s [facilitation decision](https://www.amp.quebec/decisions/exclusions/construction-nevada-inc). The regulator’s attribution is limited to the facts and named parties in that decision. A separate [official continuity decision](https://www.amp.quebec/decisions/exclusions/9551-2869-quebec-inc) illustrates the need to date formation and actual activity individually. These are administrative findings. A statutory entry based on a conviction is not a conviction for later procurement conduct.

## 4. Linkage validation

The outcome is agreement with a masked reported NEQ on **shortlisted** award comparisons. There are 18,998 distinct combinations of supplier name, candidate, alias, dated-name signal and reported identity, including 103 concordances. A base rate of 0.54% makes accuracy alone uninformative. [Counts](../reports/data/validation.csv) · [Implementation](../src/rena_watch/similarity.py)

| Decision rule | TP | FP | FN | Precision | Recall | False-positive rate |
|---|---:|---:|---:|---:|---:|---:|
| Normalized name equality | 97 | 24 | 6 | 80.2% | 94.2% | 0.127% |
| Equality plus valid dated name | 94 | 7 | 9 | 93.1% | 91.3% | 0.037% |
| Five-fold logistic score ≥0.90 | 57 | 5 | 46 | 91.9% | 55.3% | 0.026% |
| Purge candidate IDs and aliases too | 58 | 0 | 45 | 100% | 56.3% | 0 observed |

Folds group connected normalized supplier names and reported IDs (5,306 groups). The secondary purge sharply reduces training support. The high bin averaged 0.945 against 0.919 observed. Brier score was 0.000806 versus 0.005392 for a constant share. Just ten rows were in the 0.20–0.40 bin. No calibrated posterior for missing-ID records follows. The dated equality baseline offers a stronger precision–recall balance. No probabilistic link was promoted to the ledger.

**Calendar stress.** Train on the 7,408 unique comparisons with an award and first extract before 1 June 2024. Of 8,674 new post-switch combinations, 33 agree with the reported field. The model recovered 23 with three mismatches versus 29 with four mismatches for dated name equality. In a smaller slice excluding training IDs and forms, both found all ten positives among 365 candidates. Selection and low support prevent generalization. Final corrected names and a retrospective candidate dictionary remain available in this diagnostic. It does not simulate a live deployment.

The approximate name candidate stage retrieved 936 of 937 explicit positive award keys in the initial register-only scope. A short acronym failed. The expanded 959-key universe is different. The reported field can itself be stale or wrong. No independently audited precision is available for true legal identity on all unlabelled records.

## 5. Document retrieval and review effort

The local corpus contained 807 indexed files and 2,336 selected pages, 8,970 passages and 8,937 unique chunks. Test recovery against 26 known topic–document-family targets across eight topics. A press release and a copy of the same decision are not independent witnesses.

| Model or query | Found at 5 | At 10 | At 30 |
|---|---:|---:|---:|
| Multilingual E5 alone | 0 | 0 | 3 |
| BM25 | 6 | 9 | 13 |
| Reciprocal-rank fusion | 3 | 6 | 11 |
| Assisted search with administrative terms | 15 | 21 | 24 |

The last strategy uses post-hoc cues. Its improvement of 11 target families over BM25 at 30 is in-sample, with judgment informed by document reading. It does not isolate a language-model treatment effect. On 12 assisted queries examined with a narrower passage rubric, pooled precision was **6/12 at 1 and 20/36 at 3**. A relevant passage may still describe earlier conduct, a rejected inference or another legal regime. [Retrieval counts](../reports/data/retrieval.csv)

Of 65 selected claim passages in 46 families, 65 matched the recorded text offsets (36 native PDF text, 27 HTML and two OCR candidates). Both selected OCR strings were also checked against the rendered pages. Offset agreement measures excerpt fidelity to extracted text only. It cannot detect an OCR substitution, a misleading omission or a legal error. Thirty-five claims concerned declarations. Of six exact reference patterns reviewed, only one had a confirmed structured bid link. A record absent from a bidder list is a disclosure gap to investigate.

A challenge set of two undated losing invitation bids tests whether a publication field can stand in for receipt. Neither record supplied a receipt clock. A municipal resolution placed the winning offer in one process before entry despite later publication and award. Both time substitutions were rejected. This targeted test has no population denominator for illegal submissions.

The private review has 30 dossier groups and 15 questions per reviewed unit, plus separate control passes. Of the five new award-screen rows none was independently established as prohibited. That is **not** five proven false positives. A later legal resolution, full population labels, independent human annotations, labor costs and model billing records are unavailable. Legal precision at K, proportion definitively explained, incremental LLM yield, human review hours and cost per proven new lead therefore remain unknown. Do not divide research spending by zero.
