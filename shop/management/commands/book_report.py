from django.core.management.base import BaseCommand

from shop import catalog


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--fixed", action="store_true")

    def handle(self, *args, fixed, **options):
        lines = catalog.book_lines_fixed() if fixed else catalog.book_lines()
        self.stdout.write("\n".join(lines))
