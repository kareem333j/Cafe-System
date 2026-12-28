"""Serve the local POS and management builds and API together on loopback."""

import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.core.management import execute_from_command_line

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "api.settings")
    settings.ROOT_URLCONF = "api.pos_urls"
    settings.CUSTOMER_PREVIEW_PHONE = os.environ.get("CAFE_PREVIEW_PHONE", "")
    settings.CUSTOMER_PREVIEW_CODE = os.environ.get("CAFE_PREVIEW_CODE", "")
    server = ["preview.py", "runserver", "localhost:8000", "--noreload"]
    if "--photos" in sys.argv:
        with subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("manage.py")), "photo_worker"]
        ) as worker:
            try:
                execute_from_command_line(server)
            finally:
                if worker.poll() is None:
                    worker.terminate()
    else:
        execute_from_command_line(server)
