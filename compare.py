"""Run every case under each tool, alone, and write the results table to README.md.

python compare.py           run and update README.md
python compare.py --check   run and fail if README.md has other results

Needs PostgreSQL with pg_stat_statements loaded, and the rowtrap binary in $ROWTRAP.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg

from settings import DATABASES

ROOT = Path(__file__).parent
README = ROOT / "README.md"
BEGIN, END = "<!-- results: begin -->", "<!-- results: end -->"
PYTEST = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]

# (test, what it does, does it have a problem)
CASES = [
    ("test_lazy_load", "Lazy load per row, 10 rows", True),
    ("test_two_rows", "The same loop, 2 rows", True),
    ("test_in_a_fixture", "The same loop, run by a fixture", True),
    ("test_other_process", "The same loop, in a subprocess", True),
    ("test_thread_pool", "The same loop, over a pool of 4 threads", True),
    ("test_slow_loop", "The same loop, 600 ms of work per row", True),
    ("test_ids_from_a_request", "One `get()` per id, 8 ids from the caller", True),
    ("test_four_ids_from_a_request", "One `get()` per id, 4 ids", True),
    ("test_unbounded_select", "One `SELECT` that returns 1,000 rows (not an N+1)", True),
    ("test_pagination", "Keyset pagination, 6 pages", False),
    ("test_assertions_reload_rows", "The test reloads 6 rows to check them", False),
]
FIXED = [(f"{test}_fixed", "", False) for test, _, problem in CASES if problem]

# pytest-queryguard has no rule for the size of a result.
NOT_CHECKED = {("test_unbounded_select", "queryguard")}

# The options that the tools' own documentation gives for the cases they miss.
QUERYGUARD_OPTIONS = [
    "-o",
    "queryguard_small_repeat_threshold=3",
    "-o",
    "queryguard_fixtures=fail",
]
ROWTRAP_OPTIONS = ["--burst-gap-ms", "1000", "--max-possible-loops", "0"]


def run(command, database=None):
    env = {**os.environ, "DB_NAME": database} if database else None
    return subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, check=False)


def fail(message, result):
    sys.exit(f"{message} (exit code {result.returncode})\n{result.stdout}\n{result.stderr}")


def pytest_command(test, *options):
    return [*PYTEST, *options, f"tests/test_cases.py::{test}"]


def count_selects(test):
    """What PostgreSQL itself counted: SELECTs on the app's tables, with neither tool active."""
    db = DATABASES["default"]
    with psycopg.connect(
        dbname=db["NAME"],
        user=db["USER"],
        password=db["PASSWORD"],
        host=db["HOST"],
        port=db["PORT"],
        autocommit=True,
    ) as connection:
        connection.execute("CREATE EXTENSION IF NOT EXISTS pg_stat_statements")
        connection.execute("SELECT pg_stat_statements_reset()")
        result = run(pytest_command(test, "-p", "no:queryguard"))
        if result.returncode != 0:
            fail(f"{test} fails without any tool", result)
        row = connection.execute(
            "SELECT coalesce(sum(calls), 0) FROM pg_stat_statements"
            " WHERE query LIKE 'SELECT \"shop\\_%'"
        ).fetchone()
        return int(row[0])


def queryguard(test, database, *options):
    result = run(pytest_command(test, *options), database)
    if result.returncode == 0:
        return False
    if result.returncode == 1 and "queryguard: N+1 detected" in result.stdout:
        return True
    fail(f"{test} under pytest-queryguard", result)


def rowtrap(test, database, *options):
    db = DATABASES["default"]
    with tempfile.TemporaryDirectory() as directory:
        report = Path(directory) / "report.json"
        gate = [
            os.environ["ROWTRAP"],
            "ci-gate",
            "--upstream",
            f"{db['HOST']}:{db['PORT']}",
            "--json-out",
            str(report),
            *options,
        ]
        result = run([*gate, "--", *pytest_command(test, "-p", "no:queryguard")], database)
        # 2 is "a policy was violated"; a failing test would give pytest's own code.
        if result.returncode not in (0, 2) or not report.exists():
            fail(f"{test} under Rowtrap", result)
        if json.loads(report.read_text())["audit"]["intercepted_queries"] == 0:
            fail(f"{test}: no query went through Rowtrap", result)
        return result.returncode == 2


def cell(test, tool, default, with_options, problem):
    if (test, tool) in NOT_CHECKED:
        return "not checked"

    def word(flagged):
        if problem:
            return "found" if flagged else "**missed**"
        return "**flagged**" if flagged else "quiet"

    if default == with_options:
        return word(default)
    return f"{word(default)}; with options: {word(with_options)}"


def tools(test):
    # Each case has its own test database, so that cases can run side by side.
    return {
        "queryguard": (queryguard(test, test), queryguard(test, test, *QUERYGUARD_OPTIONS)),
        "rowtrap": (rowtrap(test, test), rowtrap(test, test, *ROWTRAP_OPTIONS)),
    }


def measure():
    tests = [test for test, _, _ in CASES + FIXED]
    # One by one: the counters of pg_stat_statements are shared by the whole server.
    selects = {test: count_selects(test) for test in tests}
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = dict(zip(tests, pool.map(tools, tests), strict=True))
    for test in tests:
        rows[test]["selects"] = selects[test]
        print(test, rows[test])
    return rows


def table(rows):
    lines = [
        "| Case | `SELECT`s | after the fix | pytest-queryguard | Rowtrap |",
        "|---|---:|---:|---|---|",
    ]
    for test, title, problem in CASES:
        row = rows[test]
        fixed = rows[f"{test}_fixed"]["selects"] if problem else "–"
        cells = [cell(test, tool, *row[tool], problem) for tool in ("queryguard", "rowtrap")]
        lines.append(f"| {title} | {row['selects']} | {fixed} | {cells[0]} | {cells[1]} |")
    alarms = {
        tool: sum(any(rows[test][tool]) for test, _, _ in FIXED)
        for tool in ("queryguard", "rowtrap")
    }
    lines.append(
        f"\nOf the {len(FIXED)} fixed versions, pytest-queryguard flagged {alarms['queryguard']}"
        f" and Rowtrap flagged {alarms['rowtrap']}, with or without the options."
    )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    if "ROWTRAP" not in os.environ:
        sys.exit("Set ROWTRAP to the path of the rowtrap binary.")

    results = table(measure())
    print(f"\n{results}")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(summary).write_text(results + "\n")

    readme = README.read_text()
    block = re.compile(f"{re.escape(BEGIN)}.*{re.escape(END)}", re.DOTALL)
    if not block.search(readme):
        sys.exit("README.md has no results block.")
    updated = block.sub(lambda _: f"{BEGIN}\n{results}\n{END}", readme)
    if check and updated != readme:
        sys.exit("README.md has other results than this run.")
    README.write_text(updated)


if __name__ == "__main__":
    main()
