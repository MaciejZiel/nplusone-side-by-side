"""One test per case. compare.py runs each of them alone under each tool."""

import os
import subprocess
import sys

import pytest
from django.db import connection

from shop import catalog
from shop.models import Author, Book


def test_lazy_load(make_books):
    make_books(10)
    assert len(catalog.book_lines()) == 10


def test_lazy_load_fixed(make_books):
    make_books(10)
    assert len(catalog.book_lines_fixed()) == 10


def test_two_rows(make_books):
    make_books(2)
    assert len(catalog.book_lines()) == 2


def test_two_rows_fixed(make_books):
    make_books(2)
    assert len(catalog.book_lines_fixed()) == 2


@pytest.fixture
def report(make_books):
    make_books(10)
    return catalog.book_lines()


def test_in_a_fixture(report):
    assert len(report) == 10


@pytest.fixture
def report_fixed(make_books):
    make_books(10)
    return catalog.book_lines_fixed()


def test_in_a_fixture_fixed(report_fixed):
    assert len(report_fixed) == 10


def run_report(*args):
    # The command runs in its own process, against the test database.
    env = {**os.environ, "DB_NAME": connection.settings_dict["NAME"]}
    command = [sys.executable, "manage.py", "book_report", *args]
    result = subprocess.run(command, env=env, capture_output=True, text=True, check=True)
    return result.stdout.splitlines()


@pytest.mark.django_db(transaction=True)
def test_other_process(make_books):
    make_books(10)
    assert len(run_report()) == 10


@pytest.mark.django_db(transaction=True)
def test_other_process_fixed(make_books):
    make_books(10)
    assert len(run_report("--fixed")) == 10


@pytest.mark.django_db(transaction=True)
def test_thread_pool(make_books):
    make_books(10)
    assert len(catalog.pooled_book_lines()) == 10


@pytest.mark.django_db(transaction=True)
def test_thread_pool_fixed(make_books):
    make_books(10)
    assert len(catalog.pooled_book_lines_fixed()) == 10


def test_slow_loop(make_books):
    make_books(4)
    assert len(catalog.slow_book_lines(0.6)) == 4


def test_slow_loop_fixed(make_books):
    make_books(4)
    assert len(catalog.slow_book_lines_fixed(0.6)) == 4


def test_ids_from_a_request(make_books):
    ids = [book.pk for book in make_books(8)]
    assert len(catalog.titles_for_ids(ids)) == 8


def test_ids_from_a_request_fixed(make_books):
    ids = [book.pk for book in make_books(8)]
    assert len(catalog.titles_for_ids_fixed(ids)) == 8


def test_four_ids_from_a_request(make_books):
    ids = [book.pk for book in make_books(4)]
    assert len(catalog.titles_for_ids(ids)) == 4


def test_four_ids_from_a_request_fixed(make_books):
    ids = [book.pk for book in make_books(4)]
    assert len(catalog.titles_for_ids_fixed(ids)) == 4


@pytest.mark.django_db
def test_unbounded_select():
    Author.objects.bulk_create(Author(name=f"author {i}") for i in range(1000))
    assert len(catalog.all_author_names()) == 1000


@pytest.mark.django_db
def test_unbounded_select_fixed():
    Author.objects.bulk_create(Author(name=f"author {i}") for i in range(1000))
    assert len(catalog.first_author_names()) == 100


def test_pagination(make_books):
    make_books(30)
    assert len(list(catalog.export_titles(page_size=5))) == 30


def test_assertions_reload_rows(make_books):
    make_books(6)
    books = list(Book.objects.all())
    catalog.rename_books("renamed")
    for book in books:
        book.refresh_from_db()
        assert book.title == "renamed"
