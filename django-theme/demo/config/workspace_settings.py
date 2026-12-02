"""Workspace demo with its own database and navigation."""
from .settings import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "workspace-demo.sqlite3"}}

# Inherit the complete offline icon map from settings, including operations.
NOVA_ADMIN_NAV_COMMON_MODELS = ["catalog.product", "catalog.newsitem"]
