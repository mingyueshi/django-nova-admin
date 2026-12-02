"""Explicit workspace for synthetic workflow demos; never uses demo/db.sqlite3."""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F403

workspace = os.environ.get("NOVA_DEMO_WORKSPACE", "")
if not workspace or not Path(workspace).is_absolute():
    raise ImproperlyConfigured("Set NOVA_DEMO_WORKSPACE to a new absolute directory for synthetic demo data.")
WORKFLOW_WORKSPACE = Path(workspace).resolve()
if WORKFLOW_WORKSPACE == BASE_DIR or BASE_DIR in WORKFLOW_WORKSPACE.parents:  # noqa: F405
    raise ImproperlyConfigured("Keep NOVA_DEMO_WORKSPACE outside the demo source directory.")
WORKFLOW_WORKSPACE.mkdir(parents=True, exist_ok=True)
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": WORKFLOW_WORKSPACE / "workflow-demo.sqlite3"}}
MEDIA_ROOT = WORKFLOW_WORKSPACE / "media"
STATIC_ROOT = WORKFLOW_WORKSPACE / "static"
INSTALLED_APPS = [*INSTALLED_APPS, "stock_import"]  # noqa: F405
NOVA_ADMIN_LIST_LAYOUT = "workspace"
NOVA_ADMIN_DASHBOARD_LAYOUT = "workspace"
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
