import os
import sys

from django.core.management import execute_from_command_line

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "api.settings")
    if "runserver" in sys.argv and not os.environ.get("DJANGO_SECRET_KEY"):
        raise RuntimeError("DJANGO_SECRET_KEY is required")
    if sys.argv[1:2] == ["test"]:
        # Unit clients exercise application authorization directly. Browser and
        # boundary tests explicitly install the workstation middleware.
        from django.conf import settings

        settings.MIDDLEWARE = [
            m for m in settings.MIDDLEWARE if m != "api.device.require_device"
        ]
    execute_from_command_line(sys.argv)
