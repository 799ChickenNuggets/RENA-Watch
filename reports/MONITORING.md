# What to monitor next

**Start by preserving changes to the register and the underlying authority for each change.** Losing a single archived date removed three of five direct screening records. A short provisional entry, a stay or an early reinstatement can disappear completely between monthly downloads.

This is a proposed operating procedure. No service is running and no notice, escalation or report is sent by the project.

## Recommended collection

| Cadence | Source and fields | Handle a change by |
|---|---|---|
| Each working day, subject to publisher limits | RENA and relevant authorization status, original bytes, observation time, digest, body count, partial-file flags | Diff on legal identifier and effective start, keep earlier status and reason. Verify unexpected removals against a complete second observation |
| At each publication | AMP decisions and revisions, Gazette permissions, court orders, municipal resolutions | Extract effective date, notification, expiry, instrument, scope and conditions. Link relief to a particular act |
| Weekly and at monthly consolidation | SEAO active, cancelled and final records, including additions, bidder details and revised amounts | Compare source versions. Preserve the earlier clock. Re-open moved dates, actual counterparties and new option decisions |
| Monthly, after legitimate access | Registry names and corporate events, licence changes, local orders, payments, assignments | Add effective and first-seen dates. Recompute affected edges and dependent cases only |
| Quarterly | Inspector-general reports, audits, aggregate controls and previously open cases | Reconcile disclosed action with original scope and deadline, record any correction or unresolved follow-up |
| Annually | AMP stocks, fiscal-year totals, archive coverage | Check counts and membership. Sample missed and rejected records as well as alerts |

**For the next refresh**, fill the uncovered 21–26 December tail and reconcile late December and subsequent corrections. Preserve the original cut. Look for disposition of dated official orders after the study cut without backdating later compliance into this release. Check legal amendments before applying more recent rules.

## Review sequence

```text
new source version -> validate completeness -> compare effective dates
    -> reconsider affected bids, awards, changes and service periods
    -> check identity, law, permission and contrary evidence
    -> private review -> correction, records request or appropriate authority
```

- **Quarantine data defects first.** A truncated status file, changed schema, mixed date, duplicate publication, cancelled notice, amount matching an identifier or changed unit is a data-quality event. Preserve it separately from supplier conduct.
- **Prioritize evidence of an act.** Original receipts, executed changes, exact assertions, logged use and named subcontract documents deserve earlier review than repeated address or name matches. Distinguish an urgent purchasing procedure from a permission covering a restriction.
- **Challenge each alert.** Search stays and revocations in both directions. Check time zone, signature authority, old options, reassignment, pre-entry service, guarantees, emergency orders, amounts already included and earlier official investigation. Keep alternatives alongside the lead.
- **Require human release.** Escalate only after the actual source is checked independently. Use a confidential authority channel, a narrowly scoped records request or a correction request suited to the evidence. Never publish an automated watch list.

## Measure whether the process improves

Report acquisition lag, expected files received, complete register dates, new versus changed intervals, unresolved effective exits, identifier coverage by source era, blinded match precision and recall, pending review age and time to correction. Track separate counts of administrative resolutions, permissions, confirmed discrepancies, evidence gaps, known regulator matters and newly substantiated conduct. Use denominators by opportunity and include unknowns.

Evaluate future rules on **strictly later** source vintages. Freeze the candidate set before editorial review. Sample negatives randomly within buyer type, amount and identifier strata. Keep business families and repeated notices together. Blind the second reviewer to the initial conclusion. Record minutes and direct inference cost per reviewed record and verified resolution. Test simple structured rules before models, and archive missed cases as regression tests.

## Changes most useful to request from publishers

1. An append-only RENA history with effective times, public correction reason, temporary status, relief and identifiers for decisions.
2. A permission register with statutory basis, covered act and interval, a redacted instrument identifier and revocation history.
3. Stable SEAO notice, instrument, lot, assignment and amendment keys through platform migrations. Separate award, legally operative acceptance, receipt, option exercise, service and posting dates.
4. Redacted lower-tier corporate identifiers, contract links and verification timestamps. Preserve confidentiality of natural persons and protected terms.
5. Unit, estimate, ceiling, tax and cumulative-payment flags plus a correction trail. A full lifetime amount should never be mistaken for spend during a particular period.
