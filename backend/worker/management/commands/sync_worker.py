import json
import os
import time
from argparse import ArgumentParser

from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, close_old_connections

from api.sync import Peer
from core.src.modules.platform.models import HybridTransfer
from worker.replicate import cycle, deliver


class Command(BaseCommand):
    help = "Exchange expense journal pages with a provisioned hybrid peer"

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--once", action="store_true")

    def handle(self, *args: object, **options: object) -> None:
        try:
            config = json.loads(os.environ["CAFE_SYNC_TARGET"])
            peer = Peer.load(config)
            endpoint = config["endpoint"]
            key = os.environ["CAFE_SYNC_KEY"]
        except (KeyError, ValueError, TypeError) as exc:
            raise CommandError("Missing sync provisioning") from exc
        while True:
            close_old_connections()
            try:
                if (
                    os.getenv("CAFE_HYBRID_TARGET")
                    and not HybridTransfer.objects.filter(
                        tenant_id=peer.tenant,
                        trial=peer.trial,
                        receiver=False,
                        finished__isnull=False,
                    ).exists()
                ):
                    state = "waiting"
                else:
                    state = cycle(peer, lambda body: deliver(endpoint, key, body))
            except (DatabaseError, PermissionDenied):
                state = "blocked"
            if options["once"]:
                if state not in ("idle", "waiting", "queued"):
                    raise CommandError(state)
                self.stdout.write(state)
                return
            if state != "queued":
                time.sleep(5)
