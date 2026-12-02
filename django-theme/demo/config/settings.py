"""Local demonstration settings. Do not deploy these settings to production."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or secrets.token_urlsafe(48)
DEBUG = True
NOVA_DEMO_LOOPBACK_ONLY = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
INSTALLED_APPS = [
    "nova_admin",  # Opt-in: must come BEFORE django.contrib.admin.
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "catalog", "operations",
]
MIDDLEWARE = [
    "config.local_demo.LoopbackOnlyMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "nova_admin.context_processors.theme",
        "catalog.context_processors.project_admin",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
# Deliberate project wording. Never edit Django or the reusable Nova catalogs.
LOCALE_PATHS = [BASE_DIR / "locale"]
FORM_RENDERER = "catalog.forms.ProjectAdminFormRenderer"
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
NOVA_ADMIN_ENABLED = True
NOVA_ADMIN_DEFAULT_MODE = "light"
NOVA_ADMIN_DEFAULT_PALETTE = "default"
NOVA_ADMIN_BRANDING = {"login_background": "catalog/brand/workspace-stair.webp"}
PROJECT_ADMIN_COMPACT = False

# Optional grouped navigation uses native permission-filtered available_apps.
NOVA_ADMIN_NAVIGATION = True
NOVA_ADMIN_NAV_ICONS = {
    "catalog": "lucide:package",
    "catalog.category": "lucide:folder",
    "catalog.memberprofile": "lucide:users",
    "catalog.newsitem": "lucide:file-text",
    "catalog.product": "lucide:package",
    "catalog.productcollection": "lucide:clipboard-list",
    "catalog.tag": "tag",
    "operations": "lucide:clipboard-list",
    "operations.saleorder": "lucide:shopping-bag",
    "operations.saledelivery": "lucide:truck",
    "operations.salerefund": "lucide:rotate-ccw",
    "operations.ordercase": "lucide:circle-alert",
    "operations.orderentry": "lucide:receipt-text",
    "operations.topup": "lucide:wallet",
    "operations.paymentreceipt": "lucide:receipt-text",
    "operations.paymentreceiptevent": "lucide:badge-check",
    "operations.balanceentry": "lucide:file-text",
    "operations.paymentchannel": "lucide:credit-card",
    "operations.memberaccount": "lucide:user",
    "operations.holding": "lucide:warehouse",
    "operations.review": "lucide:clipboard-check",
    "operations.reviewdecision": "lucide:shield-check",
    "operations.voucherbatch": "lucide:copy",
    "operations.voucher": "lucide:ticket",
    "operations.voucherredemption": "lucide:badge-check",
    "operations.promoter": "lucide:users",
    "operations.referral": "lucide:link",
    "operations.commission": "lucide:chart-line",
    "operations.withdrawal": "lucide:landmark",
    "operations.payoutreceipt": "lucide:receipt-text",
    "operations.agentmovement": "lucide:wallet",
    "operations.feed": "lucide:cloud",
    "operations.batch": "lucide:refresh-cw",
    "operations.sourceoffer": "lucide:download",
    "operations.quote": "lucide:chart-line",
    "operations.sitegroup": "lucide:network",
    "operations.demosite": "lucide:globe",
    "operations.siteproduct": "lucide:package",
    "operations.application": "lucide:server",
    "operations.applicationevent": "lucide:terminal",
    "operations.businessreport": "lucide:chart-column",
    "operations.reportline": "lucide:table",
    "auth": "lucide:shield-check",
    "auth.group": "lucide:users",
    "auth.user": "lucide:user",
}
NOVA_ADMIN_NAV_GROUPS = [
    {"key": "business", "label": "业务管理", "apps": ["catalog"], "icon": "lucide:package"},
    {"key": "operations", "label": "运营管理", "apps": ["operations"], "icon": "lucide:clipboard-list",
     "model_groups": {"operations": {
         "orders": {"label": "订单与履约", "models": ["saleorder", "saledelivery", "salerefund", "ordercase", "orderentry"]},
         "payments": {"label": "充值与支付", "models": ["topup", "paymentreceipt", "paymentreceiptevent", "balanceentry", "paymentchannel"]},
         "members": {"label": "会员与审核", "models": ["memberaccount", "holding", "review", "reviewdecision"]},
         "vouchers": {"label": "兑换码管理", "models": ["voucherbatch", "voucher", "voucherredemption"]},
         "promotion": {"label": "推广与结算",
                       "models": ["promoter", "referral", "commission", "withdrawal", "payoutreceipt", "agentmovement"]},
         "pricing": {"label": "采集与报价", "models": ["feed", "batch", "sourceoffer", "quote"]},
         "sites": {"label": "站点与接入", "models": ["sitegroup", "demosite", "siteproduct", "application", "applicationevent"]},
         "reports": {"label": "经营报表", "models": ["businessreport", "reportline"]},
     }}},
    {"key": "system", "label": "系统管理", "apps": ["auth"], "icon": "lucide:shield-check"},
]

# Print current page stays hidden unless the host opts in.
NOVA_ADMIN_PRINT = True
