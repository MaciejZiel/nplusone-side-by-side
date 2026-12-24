"""The application code: each function with a problem has a version without it."""

import time
from concurrent.futures import ThreadPoolExecutor

from django.db import connection

from shop.models import Author, Book


def book_lines():
    return [f"{book.title} by {book.author.name}" for book in Book.objects.all()]


def book_lines_fixed():
    books = Book.objects.select_related("author")
    return [f"{book.title} by {book.author.name}" for book in books]


def batch_lines(books):
    """One worker's batch, on one connection: Django gives each thread its own, and leaves it open."""
    try:
        return [f"{book.title} by {book.author.name}" for book in books]
    finally:
        connection.close()


def pooled_book_lines():
    books = list(Book.objects.all())
    with ThreadPoolExecutor(max_workers=4) as pool:
        batches = pool.map(batch_lines, [books[i::4] for i in range(4)])
        return [line for batch in batches for line in batch]


def pooled_book_lines_fixed():
    books = list(Book.objects.select_related("author"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        batches = pool.map(batch_lines, [books[i::4] for i in range(4)])
        return [line for batch in batches for line in batch]


def titles_for_ids(ids):
    """The ids come from the caller, for example from a request."""
    return [Book.objects.get(pk=pk).title for pk in ids]


def titles_for_ids_fixed(ids):
    books = Book.objects.in_bulk(ids)
    return [books[pk].title for pk in ids]


def slow_book_lines(seconds_per_book):
    lines = []
    for book in Book.objects.all():
        lines.append(f"{book.title} by {book.author.name}")
        time.sleep(seconds_per_book)
    return lines


def slow_book_lines_fixed(seconds_per_book):
    lines = []
    for book in Book.objects.select_related("author"):
        lines.append(f"{book.title} by {book.author.name}")
        time.sleep(seconds_per_book)
    return lines


def all_author_names():
    return [author.name for author in Author.objects.all()]


def first_author_names():
    return [author.name for author in Author.objects.order_by("pk")[:100]]


def export_titles(page_size):
    """Keyset pagination: several queries of one shape, and that is the point."""
    last_pk = 0
    while page := list(Book.objects.filter(pk__gt=last_pk).order_by("pk")[:page_size]):
        yield from (book.title for book in page)
        last_pk = page[-1].pk


def rename_books(title):
    Book.objects.update(title=title)
