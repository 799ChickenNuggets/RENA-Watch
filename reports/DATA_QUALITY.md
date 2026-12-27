# Can we trust the clocks and the totals?

**Two limits dominate.** A current register misses 2,273 of 3,958 identified enterprises in the five-year history. A late closing record can change more than once. Neither a silently missing firm nor a later end field gives the legal or operational answer.

[Coverage table](data/coverage.csv) · [Snapshots](data/snapshots.csv) · [Financial stress tests](data/lenses.csv) · [Source guide](../DATA_SOURCES.md)

## 1. Denominators and dates

Observation runs from 27 December 2021 through 26 December 2026, both endpoints included, Québec civil dates. Extracted 27 December 2026. Years 2021 and 2026 are partial. Dates in legal and procurement fields are read as reported. UTC run stamps and receipt clocks are separate. The SEAO weekly tail ends 20 December, leaving **six final days without routine coverage**. Late reports can also affect earlier months.

| Reported award year | Active lines | Notices | Explicit NEQ | Supported ID incl. explicit | Price available | End available |
|---|---:|---:|---:|---:|---:|---:|
| 2021, five days | 128 | 127 | 104 | 108 | 128 | 74 |
| 2022 | 66,106 | 53,626 | 58,999 | 61,078 | 65,317 | 37,501 |
| 2023 | 69,125 | 57,918 | 58,870 | 64,171 | 67,978 | 42,863 |
| 2024 | 68,959 | 57,906 | 47,977 | 63,868 | 67,857 | 48,747 |
| 2025 | 63,860 | 53,458 | 59,015 | 59,018 | 62,529 | 41,836 |
| 2026, incomplete | 58,121 | 48,874 | 53,628 | 53,628 | 57,176 | 28,055 |

Notices can recur across years. Deduplicate across the whole study to obtain 271,850. The 2024 identity break is large. Using only explicit identifiers would disproportionately omit business around the system change. A supported identifier is still an inference. Current-status filters can remove later corrections or cancellations from old cohorts.

## 2. What the register misses

Of 26 register dates, 18 were treated as complete observations of the published file. Eight demonstrably partial dates can establish a presence only. The first is 16 January 2021. The 24 archived dates supply 42,901 rows. The November 2026 open export and December AMP register bring the total to 46,371, with 46,315 usable identifier fields. Format mirrors are checked rather than stacked. There is no complete snapshot between 1 July 2022 and 7 February 2024.

Group on entity and reported entry day. Among 4,066 register-based histories, 159 show changed end dates, 48 disappear before a scheduled end (42 in the window), 10 have gaps in the observed series and 14 show provisional status at least once. Five pairs of dates produce overlapping period screens. Names without a number remain separate candidate keys. A projected 12 extra awards would appear if particular old end dates were allowed to run past subsequent absences. They are held apart. First non-observation does not prove a specific date or reason for reinstatement.

[Five additional short periods](../benchmark/README.md) recovered from dated decisions and stays bring the historical total to 4,071 periods and 4,044 distinct identified enterprises. Eight rows lack numbers. In-window totals are 3,982 periods, 3,958 distinct numbers and six periods without numbers. The 27 December 2026 source has 1,687 rows. **57.4% of identified in-window enterprises are absent from this last file.**

### Comparison with annual AMP stocks

These register-only comparisons predate the documentary supplement. A projection from the last register alone loses former names and former members. The observation-span check requires a later sighting. The broad variant projects nominal dates. The bounded screen caps at absence. None is a certified census.

| 31 March | AMP stock | Last file only | Observation span | Bounded | Broad |
|---|---:|---:|---:|---:|---:|
| [2021, p. 39](https://www.amp.quebec/sites/default/files/2024-11/rapportannuel-amp_2020-2021.pdf#page=39) | 1,747 | 59 | 1,653 | 1,738 | 1,744 |
| [2022, p. 39](https://www.amp.quebec/sites/default/files/2024-09/rapport_annuel_amp_2021-2022_web.pdf#page=39) | 2,214 | 115 | 2,155 | 2,211 | 2,217 |
| [2023, p. 41](https://www.amp.quebec/sites/default/files/2024-11/rapport_annuel-amp_2022-2023.pdf#page=41) | 2,344 | 438 | 2,042 | 2,339 | 2,349 |
| [2024, p. 45](https://www.amp.quebec/sites/default/files/2024-11/rapport_annuel_amp_2023-2024.pdf#page=45) | 2,369 | 911 | 2,186 | 2,366 | 2,382 |
| [2025, p. 44](https://www.amp.quebec/sites/default/files/2025-10/rapport-annuel-amp-2024-2025-web.pdf#page=44) | 2,218 | 1,356 | 2,171 | 2,220 | 2,240 |
| [2026, p. 40](https://www.amp.quebec/sites/default/files/2026-12/rapport-annuel-amp-2025-2026.pdf#page=40) | 1,964 | 1,567 | 1,922 | 1,963 | 1,983 |

Agreement to within five rows in each in-window March is useful for detecting gross omissions. Offsetting missing and excess records, revisions and different units can mask major membership errors. This check cannot estimate entity-level sensitivity.

## 3. Procurement coverage and conflicts

All **449** catalog resources were acquired, 8,556,060,768 bytes in the audited SEAO set. Three were documentation and 446 supplied structured data. Local hashes were recomputed. Catalog sizes differed for 99 resources by small systematic offsets. A local digest authenticates subsequent reuse of these bytes and does not stand in for an independently published publisher digest. Repeated filenames are separated by resource ID. Parsing and cross-vintage comparisons provide additional checks.

| Feed | Resources | Members or periods | Use |
|---|---:|---:|---|
| XML archives | 53 | 489 members, January 2009–May 2024 | Prior histories, final reports and overlap checks |
| Monthly JSON | 71 | 69 periods, March 2021–November 2026 | One selected version per month |
| Weekly JSON | 321 | 298 distinct period pairs through 20 December 2026 | Three tail weeks and version checks |
| Additional JSON archive | 1 | 16 members, January 2023–April 2024 | Alternative vintages |

The selected packages yield 910,709 releases. The primary ledger follows the most recent extract within platform, notice and award key. Renewed notices supersede 103,120 legacy keys on 86,536 processes. Older unmatched lots remain in an audit table. Among the resulting 469,999 keys across all dates, 248 have no award date. Of the 326,299 active in-window keys, **96** show multiple reported NEQs across versions, **1,016** multiple award dates and **1,982** multiple amounts. Eleven have a cancellation somewhere in their version trail. Inspect the event history before using any isolated version.

### Can XML validate JSON?

Match distinct explicit NEQ, SEAO number, award date and amount rounded to cents from 27 December 2021 to 31 May 2024. The comparison uses legacy active JSON versions and most recent XML winners before removing migrated notices. It is intentionally at a different grain from the main ledger.

| Matching result | Tuples |
|---|---:|
| Both | 111,513 |
| XML only | 3,231 |
| JSON only | 24,687 |

Among XML-only tuples, 1,724 differ on amount or precision, 1,072 lack the notice counterpart for the reconciliation, 312 have divergent or missing IDs and 123 differ on date. Among JSON-only rows, 23,689 lack a notice counterpart, 595 differ on amount or precision, 131 on ID and 272 on date. Reconciliation checks use the retained ledger and XML winners, so these labels are triage explanations. A missing tuple is not proof of an omitted contract. The two formats derive from the same system.

Changing ordering gives 328,861 dated active lines with the same five direct signals. Four XML version matches were also checked. The alternative scans preserve repeated versions, including rejected date-field substitutions. A separate migration check found 1,663 older change rows outside the selected spine, 1,659 with a same-notice, same-day counterpart. The other four need source reconciliation. They cannot silently be counted as additional spending.

## 4. Which clock?

The [SEAO source collection](https://www.donneesquebec.ca/recherche/dataset/systeme-electronique-dappel-doffres-seao) supplies its own JSON documentation. Its 2021 guide, p. 13, describes the field labelled `dateSigned` as an adjudication date. The field’s English label is insufficient evidence of signing. Only 281,344 lines have this second date and 2,645 differ from the award date. Requiring it would retain **one of five** direct screens. None of the 326,299 lines supplies a usable extracted performance start. An end appears on 199,076.

- **Reporting.** Among 980 earlier award–period comparisons, seven have an issue-field date inside the screen and 50 a first-package time there, including the seven. One also has a compatible XML entry lag. This resolves the apparent timing on the award clock only. The original issue field predates the award for 121,045 ledger lines, and trails it by over 365 days for 12,590. It is a poor proxy for when the award became visible.
- **Calendar.** 22,389 awards are dated on the first of a month and 9,054 on weekends. Nineteen of 127,148 with a closing day precede it. These observations require checking lot, phase, time zone and revisions. No universal date correction was imposed.
- **Bids.** Of 309,715 deduplicated non-direct process–bidder records with in-window closing days, 258,543 have bid evidence on 72,979 notices (255,463 with an NEQ, 256,088 with a price). Another 50,643 are rosters and 529 party mentions. Across all dates, 87,382 bid records lack a closing day. A closing day cannot establish deposit time, admissibility or award.
- **Changes.** 40,175 dated amendments on 18,308 keys have no parsed amount in that field. There are also 4,150 additional-expense records, 4,072 priced. Eleven amendments on four prior awards intersect candidate periods. Portal descriptions and decision dates were checked separately. Do not treat blank as zero.
- **Ends.** Start with 983 contract–period comparisons (954 contracts) including unknown ends. Of 336 populated ends, 260 fall past the arithmetic day-60 marker, 117 also fall inside the bounded screen and observation window, 57 have a terminal status and 60 do not. For the 57, **29** change end or cumulative amount over versions, 21 each, and 13 have an earlier field before listing. Closure can reflect a settlement or batch report. XML adds a separate prior-contract check with 2,266 rows, 1,015 linked in JSON and 11 late XML ends. These checks are not additive.

### Lost bid clocks and the closeout audit

Where another release had a unique deadline for the same process, 5,311 records were eligible for inspection and 5,266 repeated the bidder in the dated material. Recovery added one candidate deadline to the event series, already included in 12. Among records missing a deadline, 21 publication or start dates intersect a reconstructed interval. Seventeen have their last associated award before entry. Two duplicate a direct-award signal. Two name losing bidders. We rechecked the four process–enterprise pairs against 15 JSON and three XML observations. The two losing prices are visible on the portal, with no individual receipt timestamp. The winning offer in one case is dated before entry in council minutes. Neither losing offer is assigned an event date by analogy.

The closeout follow-up checked 32 individual records on the portal. Of 31 with usable option information, seven report 13 option exercises. The date of the decision remains a separate question. One late reported end has an explicit earlier termination within the simple 60-day window. Another correction describing option years conflicts with the original duration, a termination resolution and procurement of a replacement. Preserve the contradictions instead of deciding that the latest field must be correct.

## 5. Financial measurement

The nominal sum of **320,985 available original fields** is **CAD 232.694bn**. Another 5,314 are missing. An award key can be a lot, a place on a standing offer, an estimated ceiling, or a displayed unit price. One amount numerically repeats the supplier identifier. Manual checks found a radically different terminal value. This alone changes the raw sum by over $1bn when excluded. Another line shows a large decimal-shift pattern. Corrections belong in a versioned audit, separate from the published fields.

| Alternative, applied to baseline unless stated | Lines kept | Known CAD, bn | Direct screens kept |
|---|---:|---:|---:|
| Original key | 326,299 | 232.694 | 5 |
| Collapse matching title and buyer groups | 325,140 | 225.203 | 5 |
| Collapse equal notice lines and references | 318,713 | 223.181 | 5 |
| Combined stress | 318,597 | 220.866 | 5 |
| Combined plus repeated rosters | 318,585 | 220.836 | 5 |
| Explicit identifiers only | 278,593 | 212.390 | 5 |

A separate roster rule marks 429 repeated keys. The combined rule already removes most. Equal prices can be genuine and unmatched duplicates remain possible. **These alternatives are neither a confidence interval nor bounds on unique economic value.** A tax adjustment was not imposed across heterogeneous sources. Do not add cumulative, final, amendment, bid or invoice amounts to the original-field denominator.

## 6. Outside the main ledger

- **Montréal.** Recovered 19 of 21 targeted API resources. Parsed 332,233 dates and 332,220 amounts in 332,244 order records. Explicit handling recovered 5,544 mixed date strings. The snow screen examined 1,497,152 source rows and 1,496,398 linked rows. Blank contractor labels and directory reuse obstruct attribution. A city approval is not automatically a new agreement or payment. Two resources were unavailable through the tested endpoints.
- **Local comparators.** Longueuil supplied 4,036 records, 927 in-window. The Laval series examined ended before the research window. Municipal minutes, disbursement schedules and annual purchase reports supply targeted tests only. There was no province-wide supplier-payment ledger.
- **External identity checks.** The REQ snapshot holds 2,984,538 enterprises and 4,693,177 names. It cannot provide a full historical ownership graph. The RBQ check covered 54,792 licence rows with 79 supplier-screen hits. Licence status is a separate regulatory question.
- **Canada.** The federal extracts supplied 1,336,161 procurement rows, 1,588,536 corporate rows and 14 current integrity-list entries. Name screens are not identifier joins. Scope, listing date and declaration wording are jurisdiction-specific. No comprehensive historical provincial or national exclusion panel was available.

See [limitations](../LIMITATIONS.md) before turning coverage into a claim about compliance.
