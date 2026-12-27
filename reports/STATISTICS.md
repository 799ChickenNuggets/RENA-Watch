# What changes around a first recovered listing?

**Reported awards are much less common after entry for a small, selected group. Their activity was already declining relative to peers.** This retrospective contrast cannot distinguish regulatory effects from prior decline, interruption, insolvency, litigation, selection into the register or changes in publication.

[Dashboard](dashboard.html) · [Frozen cohort](data/primary_estimates.csv) · [Expanded history](data/expanded_estimates.csv) · [Pre-trends](data/primary_pretrend.csv) · [Matching code](../src/rena_watch/statistics.py)

## Population and estimand

Event time zero is the first *recovered* entry for an identified enterprise. Count distinct award **lines** by reported award day, regardless of whether a later award fell under an effective restriction. Count day zero separately. Compare the paired mean of each supplier’s outcomes over days 1 through h, at the same calendar dates for its matched peer. All contrasts below are listed minus comparison. A zero is no linked line in this source.

The five-year screening window ends 26 December 2026. **Statistical follow-up ends 20 December**, the last weekly cut. Require h plus 60 days for reporting. This statistical buffer is unrelated to the legal termination rule. The 730-day baseline combines XML through 28 February 2021 and JSON from 1 March 2021 without stacking common months. Baseline data extend to 27 December 2019. See [data coverage](DATA_QUALITY.md) for missingness and platform changes.

| One-year sample selection | Frozen | Expanded |
|---|---:|---:|
| First entries with follow-up and buffer | 1,669 | 1,671 |
| No linked award in prior 730 days | 1,629 | 1,629 |
| At least one prior line | 40 | 42 |
| Comparable pairs retained | 34 | 36 |
| With any subsequent award, listed / peer | 1 / 18 | 2 / 19 |

Four provisional records and two group-announcement histories leave the frozen comparison. Other exclusions in the design include unresolved gaps and lack of comparable peers. This yields only **2.04%** of mature first entries. The absence of linked awards may reflect a lack of observable business, reporting thresholds or missing identifiers. The first sighting of 33 register-based anchors trails recorded entry by 5–394 days, median 49. One anchor came from documentary reconstruction. Brief spells are less recoverable.

The first analysis used the then-reconstructed history. Three additional court-related periods were recovered during follow-up. We retained the first analysis for comparison, then rebuilt matching and outcomes with expanded first dates. Neither analysis was preregistered. The one-year emphasis was chosen after inspection. Analyses share data and are not independent replications.

Without the active-supplier and matching restrictions, **3 of 1,671** expanded entries have **16** award lines in the next year. Fourteen are concentrated in one group-notice history with a stay. For the two matched anchors with post-entry awards, one award follows a first complete non-observation and the other follows a stay. Neither supplies affirmative evidence of a prohibited award. A further record falls on day zero. [All first entries](data/expanded_all.csv)

## Results across horizons

The denominator changes as follow-up lengthens. The 730-day row does not imply the record observed by day 365 disappeared.

| Days after | Pairs | Listed with awards | Peers with awards | Difference, pp | 95% pair bootstrap, pp |
|---:|---:|---:|---:|---:|---:|
| 30 | 45 | 0 | 8 | −17.8 | −28.9 to −6.7 |
| 60 | 44 | 0 | 12 | −27.3 | −40.9 to −13.6 |
| 90 | 43 | 0 | 14 | −32.6 | −46.5 to −18.6 |
| 180 | 40 | 1 | 15 | −35.0 | −52.5 to −20.0 |
| 365 | 34 | 1 | 18 | −50.0 | −67.6 to −32.4 |
| 730 | 14 | 0 | 9 | −64.3 | −85.7 to −35.7 |

For the frozen 34 pairs there were **1 versus 137 lines**. The mean paired difference was −4.00 lines [−6.32, −2.03], median −1. The probability contrast had p ≈ .00010 and BH q ≈ .00040. Line counts had p ≈ .00015 and q ≈ .00042. In the 36-pair expansion the probability contrast was −47.2 pp [−66.7, −27.8], q ≈ .00082. These are nominal tests of a descriptive null under strong exchangeability assumptions.

| Other one-year outcome, frozen | Paired gap | Bootstrap interval | Interpretation |
|---|---:|---:|---|
| Distinct buyers per firm | −2.38 | −3.88 to −1.18 | Normalized buyer names |
| Retained prior buyers | −1.09 | Descriptive | Intersection with two baseline years |
| Known nominal value | −$3.10m | −$5.48m to −$1.28m | One control line lacked an amount |
| Log of one plus known dollars | −7.34 | −9.75 to −4.65 | Many zeros, no percentage interpretation |
| Value share, basis points | −0.65 | −1.09 to −0.29 | All observed known value in the same days |

The award-value gap **narrowed** from −$4.35m in the recent pre-year. Both group means fell. One control represents about 30% of post control value. The value measure adds available fields only, using zero known dollars where none are available and counting missing lines separately. The market denominator includes unidentified suppliers and covers unrelated products. It cannot measure concentration in a competition-law market. Detailed dollar cells stay in the local analysis.

## Check the counterfactual first

| Relative day | Lines per listed firm | Lines per peer | Gap |
|---|---:|---:|---:|
| −1,095 to −731, exploratory earlier year | 6.88 | 4.35 | +2.53 |
| −730 to −366 | 6.97 | 5.47 | +1.50 |
| −365 to −1 | 4.12 | 5.12 | −1.00 |
| Day zero | 0.03 | 0.00 | +0.03 |
| +1 to +365 | 0.03 | 4.03 | −4.00 |

The pre-period gap moved by −2.50 [−4.53, −0.76], q ≈ .024. The next change was −3.00. Subtract the prior change once and the residual is only **−0.50 [−3.00, +2.12]**. Linear continuation has no special causal justification. This stress test shows why a conventional difference-in-differences interpretation would be unsafe. Matching on baseline activity can itself distort trends.

A separate recalculation from exported windows recovered the 36 post contrasts, pre-period changes and six cohort totals. The prior reversal persisted in restrictions to older firms and JSON-era windows. Earlier-year coverage may be left truncated. The 90-day path omits the outer 10 days of a 730-day span and five of a 365-day span. For a common cohort compare the fixed 14 pairs across horizons. [Path](data/primary_path.csv) · [Fixed panel and sensitivity](data/primary_sensitivity.csv)

## Matching, leakage and uncertainty

1. Build profiles over the preceding 730 days at each anchor date. Require observed business, same broad procurement category, difference in log(1 + lines) no more than ln(5) and difference in log(1 + known value) no more than ln(12) if observed on both sides.
2. Select a nearest available peer by weighted absolute distances, greedily without replacement in the implementation’s date and identifier order. Include division, first postal character, buyer mix, modal buyer, recency, distinct customers, seasonal and recent shares, age and missingness. Procurement volume proxies for scale. Exact calendar alignment partially absorbs macro shocks. It cannot absorb differential regional shocks, sector exits or supplier-specific closures.
3. Main controls have no recorded entry anywhere in the reconstructed history. This future-dependent criterion, document-based exclusions, retrospective ID recovery and register survival preclude an as-of prediction claim. A risk-set design allowing future entries chose the same main controls at one year. **195 of 737** baseline lines were first captured on or after entry. Capture clocks are file observations, not proof of what an observer knew.
4. Resample pairs with replacement 20,000 times for percentile intervals. Flip signs on nonzero paired differences, enumerating up to 16 nonzero pairs and otherwise using 20,000 random draws with a plus-one correction. Main seed 27617. Apply Benjamini–Hochberg separately to 36 post-window contrasts and 21 pre-checks within each history version. The secondary independent bootstrap uses seed 20261227. The intervals condition on the chosen matches and observed history. No adjustment spans every robustness exercise, document search or case-selection decision.
5. The 34 pairs span 30 dates. Sector matches in all, industry in 31, broad postal region in 29 and top buyer in 12. Standardized differences for recent share, 90-day share and time since last award were −0.227, −0.237 and +0.226. Common buyers, common shocks, repeated tender lots and correlated horizons weaken independence. These diagnostics outweigh small p-values for causal interpretation.

## How sensitive is the comparison?

| Reanalysis, 365 days | Pairs | Listed / peers with awards | Lines, listed / peers |
|---|---:|---:|---:|
| Explicit NEQ on outcome, fixed pairs | 34 | 1 / 18 | 1 / 127 |
| Captured by entry +425 days | 34 | 1 / 17 | 1 / 95 |
| Both have explicit pre-entry ID captured before entry | 25 | 1 / 15 | 1 / 130 |
| Both active in the preceding year | 25 | 1 / 16 | 1 / 127 |
| Current registration, negative bankruptcy marker | 25 | 1 / 14 | 1 / 87 |

Collapsing to supplier × SEAO key leaves 1 versus 113. Across eight rematching designs the one-year probability gap runs from −47.1 to −70.6 pp. A trajectory-focused match changed 19 peers and gave a line gap of −3.74. The current-size and registration checks deliberately condition on later information. Four anchors and no controls carry an affirmative current bankruptcy flag, one control has missing status. The dates and reasons for interruption are unknown.

Services accounted for 27 pairs with a −40.7 pp gap. The pre- and post-June 2024 platform groups had 10 and 24 pairs respectively, both with −50 pp. These small subgroups cannot establish invariant effects. No change point, sector interaction or pooled buyer effect would be credible enough here to support individual targeting.

## Buyers and linked firms

There are 1,823 normalized purchasing units. Five date-screen records involve four units, four distinct supplier–unit pairs and three suppliers. Compare units within institutional class on size, nominal value, typical award, geography, direct purchasing, product mix, identity and price coverage, years observed, and municipal population where linked (859). Use up to 15 nearest peers, limiting the ratio of one plus line count to eight and of one plus population to six when available. Jeffreys intervals use Beta(k + ½, n − k + ½) and ignore shared suppliers. Local diagnostics separate line, identified-supplier and value denominators. **There is no established new violation numerator from which to rank buyers.** No robust corrective-action duration is observable across this population. [Coverage by class](data/actors.csv)

The documentary graph includes ten selected regulatory pairs. Test activity around the anchor’s date separately from the evidence publication date. All 64 linked award keys in one continuity panel precede the corresponding first-document field. Such relationships are usable for reconstruction, not prospective detection. A related firm’s rise from 14 to 21 lines has one of ten comparison firms at or above 21. A second rise from 20 to 57 post lines shrinks to 38 post lines under a repeated-price grouping stress test. The post subtotal falls from about $34.34m to $8.45m under that choice. Denominators are too small and selected to infer portfolio transfer. Public subcontract observations and verified changes of control are too sparse for a representative panel.

## What to collect next

Archive repeated status observations and award histories with separate effective, publication and first-seen clocks. Re-estimate prospectively on a later blind cohort with household and personal data excluded. Require identity and disclosure cutoffs at event time, group by connected business and buyer where possible, and add dated operational status, assignments and service records. Publish missingness and dropped matches before any effect estimate.
