# Eleven events, two periods, no real enterprises

From the repository root run the demonstration with no downloads.

```sh
PYTHONPATH=src python3 -m rena_watch.example
```

The [Python fixture](../src/rena_watch/example.py) inserts invented keys into a private in-memory SQLite database. The [SQL query](../src/rena_watch/example.sql) keeps the latest revision and joins only the same party and inclusive dates. The [event helper](../src/rena_watch/eligibility.py) returns a review instruction.

| Row | Why the expected answer matters |
|---|---|
| 1–2 | A correction moved the award before entry. The later release changes no commitment |
| 3 | Recorded performance past an arithmetic boundary requires checking relief and actual work |
| 4–5 | The first and last days are both retained. Seek a receipt or classify a change |
| 6–7 | A later payment and continued work under temporary status require different handling |
| 8 | Unknown status stays unknown |
| 9–10 | A new subcontract calls for review. A similar key does not inherit the original period |
| 11 | A missing event date cannot be filled with the publication date |

Try changing the second revision of row 1 in an isolated copy. The date join should change while the count of distinct acts stays at eleven. The fixture simplifies the legal model. For statutory transitions and exceptions, see the [legal guide](../LEGAL_FRAMEWORK.md). For an aggregate walkthrough, open the [notebook](../notebooks/aggregate_walkthrough.ipynb).
