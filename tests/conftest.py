import pytest

from shop.models import Author, Book


@pytest.fixture
def make_books(db):
    def make(count):
        authors = Author.objects.bulk_create(Author(name=f"author {i}") for i in range(count))
        return Book.objects.bulk_create(
            Book(title=f"book {i}", author=author) for i, author in enumerate(authors)
        )

    return make
