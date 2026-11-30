"""Loopback-only Nova review with its own synthetic SQLite database."""
from .settings import *  # noqa: F403

NOVA_ADMIN_LIST_LAYOUT = "workspace"
NOVA_ADMIN_DASHBOARD_LAYOUT = "workspace"
NOVA_ADMIN_LOGIN_LAYOUT = "workspace"
NOVA_ADMIN_BRANDING = {"login_background": "catalog/brand/workspace-stair.webp"}
INSTALLED_APPS = [*INSTALLED_APPS, "stock_import"]  # noqa: F405
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "complete-review.sqlite3",  # noqa: F405
    },
}
