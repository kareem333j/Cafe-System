import os
import secrets

# Ephemeral key for checks only. A live server must use a persistent secret.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or secrets.token_urlsafe(64)
DEBUG = False
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]
ROOT_URLCONF = "api.urls"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django_otp.plugins.otp_totp",
    "core.src.modules.tenancy",
    "core.src.modules.platform",
    "core.src.modules.catalog",
    "core.src.modules.floor",
    "core.src.modules.orders",
    "core.src.modules.payroll",
    "core.src.modules.reporting",
    "core.src.modules.identity",
    "core.src.modules.audit",
    "worker",
]
DESKTOP_KEYS = tuple(
    key
    for key in os.getenv("CAFE_DESKTOP_KEYS", "").split(",")
    if len(key) == 64 and key.isascii()
)
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "api.device.require_device",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("PGDATABASE", "cafe"),
        "USER": os.getenv("PGUSER", "cafe"),
        "HOST": os.getenv("PGHOST", "127.0.0.1"),
        "PORT": os.getenv("PGPORT", "5432"),
    }
}
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
USE_TZ = True
TIME_ZONE = "UTC"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 8 * 60 * 60

CUSTOMER_INDEX_KEY = os.environ.get("CAFE_CUSTOMER_INDEX_KEY", "")
CUSTOMER_PHONE_KEY = os.environ.get("CAFE_CUSTOMER_PHONE_KEY", "")
CUSTOMER_PREVIEW_PHONE = ""
CUSTOMER_PREVIEW_CODE = ""

PLATFORM_MFA = os.environ.get("CAFE_PLATFORM_MFA", "0") == "1"

# Never generate an ephemeral key for recovery files.
CAFE_BACKUP_KEY = os.getenv("CAFE_BACKUP_KEY", os.getenv("DJANGO_SECRET_KEY", ""))
CAFE_RECOVERY_TARGET = os.getenv("CAFE_RECOVERY_TARGET", "") == "isolated"
