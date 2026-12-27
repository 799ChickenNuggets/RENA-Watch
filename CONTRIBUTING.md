# Contributing to RENA-Watch

**Most useful contributions improve date reconstruction, document retrieval or counterexamples.** Submit a focused change with a synthetic fixture. Keep individual case details out of the repository.

## Development

From a clean checkout with Python 3.12 or later, run the base checks with the standard library.

```sh
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/src"
python3 -m unittest discover -s tests -v
python3 -m rena_watch.example
python3 -m rena_watch.verify
```

Install the analysis extra for optional integration tests and local source builds. Use a new directory outside the checkout for every experiment. See [replay](docs/REPLAY.md). Do not point a test at a production data directory.

## Review checklist

- Explain which event, statutory version and unit of analysis change. Preserve raw effective dates and original units. Add an edge test for the opposite conclusion.
- Include expected and actual aggregate counts, denominator, missingness and sensitivity to alternate keys. For model changes, group duplicates, separate training and holdout time, state what the labels mean and compare against a simple baseline.
- Include a source URL and locator for a rule change. Keep legislative transition and savings logic explicit. Avoid copying documents.
- For SQL or identity changes, preserve provenance and tie-breaking. Keep an audit of contested merges. No network use in unit tests.
- For dashboard changes, test offline, keyboard navigation, narrow layouts, clear units, exporting and uncertainty labels. Do not load analytics or remote assets.
- Check staged files, archive contents, generated output and prior commits. Never attach raw input, credentials, personal data or unresolved records.

Read [ethics](ETHICS.md), [disclosure](RESPONSIBLE_DISCLOSURE.md) and [third-party conditions](NOTICE.md) first. Proposals to identify or rank people or businesses from the screen are out of scope.
