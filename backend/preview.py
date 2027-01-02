"""Serve the local POS and management builds and API together on loopback."""

import os
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

from django.conf import settings
from django.core.management import execute_from_command_line

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "api.settings")
    settings.ROOT_URLCONF = "api.pos_urls"
    settings.CUSTOMER_PREVIEW_PHONE = os.environ.get("CAFE_PREVIEW_PHONE", "")
    settings.CUSTOMER_PREVIEW_CODE = os.environ.get("CAFE_PREVIEW_CODE", "")
    server = ["preview.py", "runserver", "localhost:8000", "--noreload"]
    with ExitStack() as stack:
        jobs = []
        if os.getenv("CAFE_HYBRID_TARGET") and os.getenv("CAFE_HYBRID_KEY"):
            jobs.append(["hybrid_worker"])
        if os.getenv("CAFE_SYNC_TARGET") and os.getenv("CAFE_SYNC_KEY"):
            jobs.append(["sync_worker"])
        if "--photos" in sys.argv:
            jobs.append(["photo_worker"])
        if directory := os.getenv("CAFE_SERVER_BACKUPS"):
            jobs.append(["backup_worker", "--folder", directory])
        for job in jobs:
            process = stack.enter_context(
                subprocess.Popen(
                    [sys.executable, str(Path(__file__).with_name("manage.py")), *job]
                )
            )
            stack.callback(process.terminate)
        execute_from_command_line(server)
