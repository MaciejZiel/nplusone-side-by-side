# N+1 queries, side by side

The same small Django app on PostgreSQL, checked by two tools that look for N+1 queries from opposite ends:

- [pytest-queryguard](https://github.com/MaciejZiel/pytest-queryguard) 1.5.0 is a pytest plugin. It runs inside the test process and sees the ORM: which relationship was loaded, and on which line.
- [Rowtrap](https://github.com/rossbuckley/rowtrap) 1.4.0 sits between the tests and PostgreSQL. It sees every query on the wire, whichever process or language sent it, and the rows that came back.

I wrote pytest-queryguard, so read this with that in mind. The cases are not a random sample: I picked them with both tools' documentation open, to show where each approach stops working. Ross Buckley, who wrote Rowtrap, [checked its setup and the explanations below](https://github.com/MaciejZiel/nplusone-side-by-side/pull/1) and added the thread pool case. If a case is missing or set up unfairly, open a pull request.

## Results

<!-- results: begin -->
| Case | `SELECT`s | after the fix | pytest-queryguard | Rowtrap |
|---|---:|---:|---|---|
| Lazy load per row, 10 rows | 11 | 1 | found | found |
| The same loop, 2 rows | 3 | 1 | found | **missed** |
| The same loop, run by a fixture | 11 | 1 | **missed**; with options: found | found |
| The same loop, in a subprocess | 11 | 1 | **missed** | found |
| The same loop, over a pool of 4 threads | 11 | 1 | found | found |
| The same loop, 600 ms of work per row | 5 | 1 | found | **missed**; with options: found |
| One `get()` per id, 8 ids from the caller | 8 | 1 | found | **missed**; with options: found |
| One `get()` per id, 4 ids | 4 | 1 | **missed**; with options: found | **missed** |
| One `SELECT` that returns 1,000 rows (not an N+1) | 1 | 1 | not checked | found |
| Keyset pagination, 6 pages | 7 | – | quiet | quiet; with options: **flagged** |
| The test reloads 6 rows to check them | 7 | – | quiet | **flagged** |

Of the 9 fixed versions, pytest-queryguard flagged 0 and Rowtrap flagged 0, with or without the options.
<!-- results: end -->

"Found" and "flagged" both mean that the tool failed the run; the last two cases have nothing to fix in the app. Each case runs alone, with the tool's default settings. "With options" is a second run with the settings its documentation gives for such a case:

- pytest-queryguard: `queryguard_small_repeat_threshold=3` and `queryguard_fixtures=fail`
- Rowtrap: `--burst-gap-ms 1000 --max-possible-loops 0`

The `SELECT` columns don't come from either tool. They are what PostgreSQL counted in `pg_stat_statements` for the app's tables, with both tools off.

## Why they differ

- **2 rows:** Rowtrap needs at least 3 different parent rows, because batching one or two saves nothing. pytest-queryguard sees the ORM load the same relationship for a second object, and that is enough.
- **Fixture:** pytest-queryguard measures only the test body, so that rows seeded in fixtures don't raise alarms. An N+1 that runs in a fixture passes, unless `queryguard_fixtures = fail` (new in 1.5.0) checks fixtures too. On the wire there is no difference between a fixture and a test.
- **Subprocess:** the plugin sees only its own process. Rowtrap sees every process that connects through it.
- **Slow loop:** Rowtrap ends a loop after a pause of 500 ms. `--burst-gap-ms` raises that.
- **Ids from the caller:** Rowtrap reports an N+1 when an earlier `SELECT` returned the keys. Here none did, so it lists a "possible loop" from 5 different values on, and fails only with `--max-possible-loops`. pytest-queryguard counts repeats of one statement: 5 by default, fewer with `queryguard_small_repeat_threshold`.
- **Pagination:** six pages take seven queries, because the last one finds nothing. To `--max-possible-loops 0` they are one query repeated with different values.
- **Reloading rows:** these queries come from the test's own assertions. pytest-queryguard knows the calling line and leaves test code out. Rowtrap doesn't see the caller, and the queries are real.

In short, the plugin names the line and the relationship to fix, but it only works in Python tests on Django or SQLAlchemy. The tap works with any language and sees queries from outside the test body, but it needs PostgreSQL and can't tell test code from app code.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Docker, and for the last two commands [Rowtrap](https://github.com/rossbuckley/rowtrap#run-it-locally-or-in-other-ci):

```bash
docker run -d --rm --name nplusone-demo -p 127.0.0.1:55432:5432 \
  -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=demo \
  postgres:17 -c shared_preload_libraries=pg_stat_statements
export DB_PORT=55432

uv run pytest                                         # pytest-queryguard
rowtrap ci-gate --upstream 127.0.0.1:55432 -- \
  uv run pytest -p no:queryguard                      # Rowtrap
ROWTRAP=$(which rowtrap) uv run python compare.py     # the table above
```

Both test runs are supposed to fail. `docker stop nplusone-demo` removes the database.

The code with the problems and its fixes is in [shop/catalog.py](shop/catalog.py), and the tests are in [tests/test_cases.py](tests/test_cases.py). CI runs the comparison on every push and fails if this table no longer matches.

## Add a case

1. Write a test in `tests/test_cases.py`. If it has a problem, add a second test named `<test>_fixed` that does the same work without it.
2. Add a line to `CASES` in `compare.py`.
3. Run `compare.py`, which updates the table.
