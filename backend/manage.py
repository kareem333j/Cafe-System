import os
import sys

from django.core.management import execute_from_command_line

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "api.settings")
    if "runserver" in sys.argv and not os.environ.get("DJANGO_SECRET_KEY"):
        raise RuntimeError("DJANGO_SECRET_KEY is required")
    execute_from_command_line(sys.argv)
