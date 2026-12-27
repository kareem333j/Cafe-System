"""Serve the local POS and management builds and API together on loopback."""

import os

from django.conf import settings
from django.core.management import execute_from_command_line

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "api.settings")
    settings.ROOT_URLCONF = "api.pos_urls"
    execute_from_command_line(
        ["preview.py", "runserver", "localhost:8000", "--noreload"]
    )
