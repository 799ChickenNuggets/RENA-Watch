# Reproduce the results

**Choose the smallest build that answers your question.** A self-contained audit checks the released aggregates. A source build reconstructs the direct screen from public archives and procurement disclosures. The extended analysis additionally needs licensed data, historical evidence and reviewed annotations.

| Route | Internet | Private inputs | Output |
|---|---|---|---|
| A · Audit the release | No | None | Cross-footed tables, synthetic SQL, regenerated dashboard |
| B · Rebuild the direct screen | Optional for missing files | None supplied by the research team | Register histories, award ledger, date checks, summary |
| C · Extend to private evidence | Offline after acquisition | Own permitted sources and documentary coding | Local crosswalk, graph, candidate review, statistics and staged aggregates |

Work in a checkout with the same case-sensitive filenames. Python 3.12.13 on macOS ARM64 was used. The base route uses the Python standard library. The source routes use POSIX paths, symbolic links, DuckDB, PyArrow and pinned packages. Native libraries, package wheels and floating-point reduction order can vary across platforms. The full catalog is several gigabytes. Use a protected, dedicated volume with ample scratch space.

## A. Audit the release

From the repository root, even before installing a package, run the following.

```sh
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/src"
python3 -m unittest discover -s tests -v
python3 -m rena_watch.example
python3 -m rena_watch.verify
python3 -m rena_watch.dashboard --dest ../dashboard-local.html
```

The package entry points are equivalent after installation. Keep the checkout as the working directory for data files, tests and reports. The wheel contains the modules, SQL fixture and rendering template. It does not duplicate the released report tree. Optional integration tests skip if the relevant packages are unavailable. The [notebook](../notebooks/aggregate_walkthrough.ipynb) contains the same public-data boundary. It can be opened in an existing notebook environment.

The checks compare the CSV and JSON records, independent totals, expected date logic, dimensions, synthetic cases and rendered HTML. Success here verifies a release internally. Source accuracy requires the next level.

## B. Direct award screen from frozen public records

Use a virtual environment. The full optional set also prepares the document and model tools. [Environment snapshot](../requirements-analysis.txt) is a version list from the analysis machine. It is not a hash lock for all platforms.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -c requirements-analysis.txt '.[analysis]'
export PYTHONPATH="$PWD/src"
export PYTHONDONTWRITEBYTECODE=1
python -m unittest discover -s tests -v
python -m rena_watch.core --help
```

Keep a separate cache and empty run directory **outside** this checkout. Do not mix them with a prior development database. The source paths follow the two indexes.

```text
../public-cache/
  archive/cache/<source_filename>   28 captured files for 24 dates
  seao/<filename>                   449 catalog resources
  rena/<filename>                   the two November open formats
  amp/liste.xml                     the December register
```

[Historical capture index](../benchmark/archive_sources.csv) · [452 current-source pins](../benchmark/register_procurement_sources.csv). Preserve the indexed filenames, including disambiguated duplicate names. Source bytes are not bundled. The script checks index integrity and file hashes. It reconstructs the archival rows from the pinned XML, JSON, tabular HTML and PDF sources.

```sh
python -m rena_watch.core --cache ../public-cache --home ../public-run
```

With appropriate access and terms, append `--online` to download **missing** source files to a dedicated cache. Do not replace missing vintages with today’s bytes. Downloading is optional and is never part of tests. Hosts can restrict automated access, change files or withdraw snapshots. A missing resource, access block or digest mismatch stops the frozen build. Keep changed data for a separately identified analysis if permitted. To retry an interrupted run, keep the same mode, cache and run directory after investigating the cause.

If the live lists have rolled over, one tested fallback omits precisely those two observation dates while retaining the historical archive and all procurement pins.

```sh
python -m rena_watch.core --cache ../public-cache --home ../archive-run --archives-only
```

Read `core-results.json` and `checkpoints/core_result.json` in the selected home. Both runs were executed from empty analysis directories and the local pinned bytes. Remote availability of every future download is not asserted.

| Result | Full source pins | Archive dates only | Extended local analysis |
|---|---:|---:|---:|
| Canonical register dates | 26 | 24 | 26 plus dated decisions |
| File observations | 46,371 | 42,901 | 46,371 |
| Periods touching window | 3,977 | 3,927 | 3,982 |
| Active original award keys | 326,299 | 326,299 | 326,299 |
| Explicit NEQ matches, any date | 937 | 901 | 959 |
| Same NEQ inside a period | 5 | 5 | 5 |
| Original fields on those five | $594,429.10 | $594,429.10 | $594,429.10 |
| Closing-date hits | 8 | 8 | 12 |
| Modifications / earlier contracts | 11 / 4 | 11 / 4 | 11 / 4 |

The extra five historical periods add linked identifiers and earlier activity. Closing checks also use a separate recovery of dates from compatible releases. No broader linkage or editorial label is required to reproduce the five explicit award matches. An archive-only replay with fewer dates is not evidence that the final register has no value.

### Minimal SQL check

Use an analysis copy or a read-only DuckDB connection. The semijoin prevents counting an award twice when related periods overlap.

```sql
SELECT count(*) AS lines, round(sum(a.amount),2) AS face_cad
FROM scope a
SEMI JOIN eligible_screen p
  ON a.neq=p.neq AND a.award_on BETWEEN p.listed AND p.screen_end;
```

## C. Local research extension

This route reproduces the research build **with the same curated cache**. The public release omits restricted data and the private annotation rows. A new team will need its own lawful sources and readings. The default complete extension cannot run from a public checkout alone.

1. Prepare a clean research directory with `01_raw_sources` containing the original resources, register reconstruction, agency and local records, registry material, evidence and annotations. Keep it separate from the direct-screen home. Copy only files you are authorized to process. Freeze the raw index first.
2. Use `fetch.py` for the current Québec catalogs, `archival.py` for pinned archive restoration, `amp.py` and `amp_extra.py` for the agency corpus, `mtl.py` for the city data portal and `evidence.py` for a trusted, locally reviewed queue of relative path, URL, title and terms in tab-separated form. These collection utilities may access the network. A fresh catalog represents a **new vintage**. No crawler produces the legal or case judgments. If a browser offers a public download under conditions, respect those conditions. Stop at authentication or access restrictions.
3. Populate the tables referenced by `review.py`, `overlay.py` and `supplement.py`. Under `annotations` these include status and later acts, document metadata, passage claims, declaration review, relationship and organizational records, award reviews, page limits and retrieval controls. Preserve the underlying French excerpts and dates privately. Declaration review and editorial preparation are separate from bulk recomputation.
4. The optional encoder is pinned by revision and SHA-256 in [model.py](../src/rena_watch/model.py). Use local approved weights, or after checking the model terms run `python -m rena_watch.model ../models/e5-small` to fetch the ONNX file and tokenizer. Ensure local OCR assets are available for the source corpus. No hosted inference calls occur in the analysis pipeline.
5. From a clean directory with the cached inputs, run one of these alternatives.

```sh
python -m rena_watch.pipeline --home ../research-run --model ../models/e5-small
```

Or reuse the frozen `02_normalized_data/documents` directory containing inventory, page, retrieval, OCR and semantic Parquet derivatives.

```sh
python -m rena_watch.pipeline --home ../research-run --reuse-documents
```

The runner uses `RENA_HOME` for its child processes. Each successful or failed stage appends to `checkpoints/runs/steps.jsonl` along with a log and elapsed time. Inspect failures before resuming with `--start` and optionally `--through`. A run must retain its dependencies. Use a new home for changed raw inputs, analytic definitions or cached model versions. Do not run stages that write to the same database concurrently. Aggregate staging never publishes.

### Code map

| Modules under [src/rena_watch](../src/rena_watch) | Material transformation |
|---|---|
| `common, fetch, evidence, discovery, archival, amp, amp_extra, mtl` | Source access, caching, records of retrieval, archive reconstruction and local storage |
| `req, seao, history, lifecycle` | Typed registry, date-aware releases, status bounds, revision selection, XML reconciliation |
| `identity, match, additional, similarity` | Canonical keys, structured bridges, secondary sources, alternative candidates and held-out comparisons |
| `documents, model, review` | Document families, OCR, text retrieval and exact passage checks |
| `eligibility, screen, audit, overlay, reconcile, permission_checks` | Event clocks, version tests, documentary additions, bidder and official decision checks |
| `lots, networks, linked_activity, authorities` | Key and lot collisions, bounded graph, related-activity and institutional comparisons |
| `financial, rosters, municipal, calendar_audit, undated` | Amounts, repeated records, city clocks, missing bid clocks and counterexamples |
| `statistics, supplement, holdout` | Paired diagnostics, later history builds, hidden observations and stability |
| `aggregate, dashboard, verify, example` | Reviewed table projection, offline rendering, cross-footing and invented examples |
| `core, pipeline` | Entry points for the two data builds |

## Measured compute and reproducibility

| Local test | Elapsed | Evidence |
|---|---:|---|
| Core source build, full | 189.96 s | 209.93 process CPU s, peak resident set about 3.20 GiB |
| Core using archive-only status | 187.24 s | 207.44 process CPU s, peak about 3.73 GiB |
| Research replay with cached text | 276.16 s for the initial pass | Later calendar, holdout, invitation and aggregate checks also rerun. Latest stage timings sum to about 280 s |
| Fresh OCR, extraction and embedding check | 500.63 s | Tested separately on the same local evidence, without adding acquisition time |

The private database was about 2.33 GB. SEAO source bytes alone were about 8.56 GB. Allow room for archives, revisions, scratch space and a separate output database. CPU times above are per process where recorded, not total machine charges. Runs can overlap. They exclude acquisition, decisions, search and editorial work. No reliable invoiced token total, labor rate, hosting cost or cost per new violation is available.

The source-only build regenerated the historical register rows byte for byte. The independent analysis replay reproduced all 27 staged CSVs and their JSON representation byte for byte, including after publication filtering. The separate text replay gave identical page, inventory, retrieval and OCR files. For 8,970 rows across 12 semantic scores, the largest absolute float difference was about 3.58 × 10⁻⁷. The 30, 100, 500 and 1,000 highest-ranked row sets agreed for every query. This measures replay stability on these inputs. It does not establish semantic accuracy.
