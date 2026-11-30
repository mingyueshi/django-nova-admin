"""Opt-in workspace login for the local Django demo."""
from .settings import *  # noqa: F403

NOVA_ADMIN_LOGIN_LAYOUT = "workspace"
NOVA_ADMIN_BRANDING = {"login_background": "catalog/brand/workspace-stair.webp"}
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "workspace-demo.sqlite3"}}

NOVA_ADMIN_NAV_ICONS = {"catalog.product": "box", "catalog.newsitem": "file", "catalog.category": "folder",
                        "catalog.tag": "tag", "catalog.memberprofile": "users"}
NOVA_ADMIN_NAV_COMMON_MODELS = ["catalog.product", "catalog.newsitem"]
