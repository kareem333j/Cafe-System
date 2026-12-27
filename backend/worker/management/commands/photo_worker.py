import time
from argparse import ArgumentParser

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from worker.photos import sweep


class Command(BaseCommand):
    help = "Process private menu photos for active grants"

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--once", action="store_true")

    def handle(self, *args: object, **options: object) -> None:
        while True:
            close_old_connections()
            count = sweep()
            if options["once"]:
                return
            if not count:
                time.sleep(2)
