"""Workspace demo with its own database and navigation."""
from .settings import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "workspace-demo.sqlite3"}}

NOVA_ADMIN_NAV_ICONS = {"catalog.product": "box", "catalog.newsitem": "file", "catalog.category": "folder",
                        "catalog.tag": "tag", "catalog.memberprofile": "users"}
NOVA_ADMIN_NAV_COMMON_MODELS = ["catalog.product", "catalog.newsitem"]
