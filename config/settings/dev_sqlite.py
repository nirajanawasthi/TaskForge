from .dev import *  # noqa: F401,F403

# Local-only fallback while Docker is down. Run the real test suite on PostgreSQL.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "dev.sqlite3",
    }
}
