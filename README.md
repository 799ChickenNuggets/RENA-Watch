# RENA-Watch

**Do debarred contractors continue receiving public business?**  
A five-year analysis of Québec procurement and corporate networks  
[Français](README.fr.md) · 27 December 2021 to 26 December 2026 · Research snapshot of 27 December 2026

**Yes, in specific cases already documented by authorities.** The evidence includes continued performance of an earlier contract and public subcontracts routed to an ineligible enterprise. A search confined to new awards to the prime contractor can miss both. [AMP order, pp. 1–4](https://www.amp.quebec/sites/default/files/2026-11/ordonnance-2026-07-mcgill.pdf) · [AMP subcontract decision](https://www.amp.quebec/decisions/exclusions/les-entreprises-geniam)

**This study did not establish a new prohibited award, intentional deception or fraud.** Five award lines passed an exact-identifier and date screen. The unresolved questions concern legal formation, a merger and gaps between register observations. An amount under review is a published field. It cannot establish a loss.

[Open the offline dashboard](reports/dashboard.html) · [Read the paper](reports/TECHNICAL_REPORT.md) · [Check the law](LEGAL_FRAMEWORK.md) · [See the benchmark](benchmark/README.md)

Download and open the HTML locally in a browser. GitHub’s source viewer displays code. The dashboard uses embedded tables with no remote assets, requests or tracking.

## What the public records show

| Measure | Result | What it counts |
|---|---:|---|
| Procurement | 326,299 | Active award lines on 271,850 notices |
| In-window register histories | 3,958 | Distinct reported Québec enterprise numbers (NEQs) across 3,982 periods, including six periods without an NEQ in the period count only |
| Explicit identifiers | 278,593 | Award lines with an NEQ, 85.4% of all lines |
| Same NEQ in both sources, period touching the window | 959 | Explicit NEQ matches, irrespective of the award date within the window |
| Award dates inside candidate periods | 5 | Three NEQs, CAD 594,429.10 in original fields |
| Bid deadlines inside candidate periods | 12 | Deposit timing unavailable. One also appears as an award |
| Amendments inside candidate periods | 11 | Four earlier contracts. Eight changes fall past the arithmetic day-60 marker |

**Three of the five dates depend on one July 2022 snapshot.** Only two survive every single-snapshot omission. A second contract date field is present on just one of the five lines. [Snapshot tests](benchmark/README.md) Verification requires the original instruments, the enterprise’s effective status and any applicable permission. There is no defensible monetary estimate of prohibited work from the new signals.

### The strongest reason to reconstruct history

The AMP counted 2,214 entries on 31 March 2022. Projecting the latest register onto that date gives 115. Reconstructing the history gives 2,211. Similar counts can conceal different membership. [Annual report, p. 39](https://www.amp.quebec/sites/default/files/2024-09/rapport_annuel_amp_2021-2022_web.pdf#page=39) · [Five annual comparisons](reports/data/stock.csv)

### The statistical result has a warning attached

In the frozen matched comparison, one of 34 listed suppliers and 18 of 34 peers had an award in the following year. With three more historical periods recovered, the figures were two of 36 and 19 of 36. The gap was changing **before** entry. The comparison cannot identify the effect of listing, and follow-up includes days outside effective restrictions. [Event-study results and checks](reports/STATISTICS.md)

## Reproduce the public release

Python 3.12 or newer. From this directory on macOS or Linux, the following route needs no packages or network.

```sh
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/src"
python3 -m unittest discover -s tests
python3 -m rena_watch.example
python3 -m rena_watch.verify
python3 -m rena_watch.dashboard --dest ./dashboard-local.html
```

The checks compare 27 CSVs with their JSON representation, reconcile totals, test dates and regenerate the HTML byte for byte. Optional integration tests run when the analysis dependencies are installed. For a virtual environment and package entry points, use the following commands.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install .
rena-check
rena-demo
```

For the data build, install `.[analysis]` with the [recorded environment](requirements-analysis.txt). Read [local replay](docs/REPLAY.md) before acquiring data. Keep inputs outside the checkout. The released aggregate reproduction is self-contained. The original source build also needs time-stamped registers, locally curated evidence and licenses. Live sites can change.

## Research path

```mermaid
flowchart LR
  S[SEAO releases and revisions] --> A[Distinct award and event clocks]
  H[Register observations and orders] --> P[Bounded episodes]
  R[Names and registry events] --> I[Identity evidence]
  I --> J[Time and identity joins]
  A --> J
  P --> J
  J --> V[Private verification against source documents]
  J --> C[Matched comparisons]
  V --> G[Reviewed aggregates]
  C --> G
  G --> D[Paper and dashboard]
```

| Task | Start here |
|---|---|
| Understand the logic | [Methods](METHODOLOGY.md) · [Source and schema guide](DATA_SOURCES.md) · [Dictionary](docs/DICTIONARY.md) |
| Check coverage and exceptions | [Quality report](reports/DATA_QUALITY.md) · [126 dated rules](legal_rules.csv) · [Limitations](LIMITATIONS.md) |
| Repeat or extend the work | [Code map](docs/REPLAY.md) · [Synthetic cases](examples/README.md) · [Monitoring recommendations](reports/MONITORING.md) |
| Raise a methodological issue | [Contributing](CONTRIBUTING.md) · [Ethics](ETHICS.md) · [Responsible disclosure](RESPONSIBLE_DISCLOSURE.md) |
| Review reuse rights | [Code license](LICENSE) · [Third-party material](NOTICE.md) |

This repository contains research software, original analysis and reviewed aggregates. Private evidence, individual leads, source copies and corporate crosswalks are deliberately excluded. No public ranking of enterprises or buyers is supported. This is independent research with no endorsement by the authorities.
