# N+1 queries, side by side

The same small Django app on PostgreSQL, checked by two tools that look for N+1 queries from opposite ends:

- [pytest-queryguard](https://github.com/MaciejZiel/pytest-queryguard) 1.4.0 is a pytest plugin. It runs inside the test process and sees the ORM: which relationship was loaded, and on which line.
- [Rowtrap](https://github.com/rossbuckley/rowtrap) 1.4.0 sits between the tests and PostgreSQL. It sees every query on the wire, whichever process or language sent it, and the rows that came back.

I wrote pytest-queryguard, so read this with that in mind. The cases are not a random sample: I picked them with both tools' documentation open, to show where each approach stops working. If one is missing or set up unfairly, open a pull request.

## Results

<!-- results: begin -->
<!-- results: end -->

"Found" means the tool failed the run. Each case runs alone, with the tool's default settings. "With options" is a second run with the settings its documentation gives for such a case:

- pytest-queryguard: `queryguard_small_repeat_threshold=3`
- Rowtrap: `--burst-gap-ms 1000 --max-possible-loops 0`

The `SELECT` columns don't come from either tool. They are what PostgreSQL counted in `pg_stat_statements` for the app's tables, with both tools off.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Docker:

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
