"""Explicit demo template integration with Django's native admin helpers."""
from copy import copy
from hashlib import sha256
from importlib.resources import files

from django import template
from django.db import DatabaseError
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import pgettext

from catalog.charts import product_activity_chart, product_chart_filters, product_status_chart
from catalog.forms import chinese_admin, chinese_label

register = template.Library()
register.simple_tag(product_chart_filters)
register.simple_tag(product_activity_chart)
register.simple_tag(product_status_chart)
register.filter("project_label", chinese_label)


@register.simple_tag
def product_kpis(request, app_list):
    from catalog.navigation import demo_product_badges

    try:
        counts = demo_product_badges(request, app_list)
    except DatabaseError:
        return {"unavailable": True}
    if "catalog.product" not in counts:
        return {"cards": []}
    return {"cards": [{"label": pgettext("Nova demo", "Visible products"), "value": counts["catalog.product"]}]}


@register.simple_tag(takes_context=True)
def notification_link(context):
    from catalog.models import ProductNotification
    from catalog.navigation import visible_product_admin
    from catalog.notifications import visible_notifications
    from catalog.product_board import can_view_board

    request = getattr(context, "request", None) or context.get("request")
    if request is None:
        return None
    owner = visible_product_admin(request, context.get("available_apps") or [])
    if not hasattr(owner, "notifications_view") or not can_view_board(request, owner):
        return None
    url = reverse("admin:catalog_product_notifications", current_app=owner.admin_site.name)
    if "notification_unread" in context:
        return {"url": url, "unread": context["notification_unread"]}
    try:
        unread = visible_notifications(request, owner, ProductNotification.objects.filter(read_at__isnull=True)).count()
    except DatabaseError:
        unread = None
    return {"url": url, "unread": unread}


# Full native-template signatures, reviewed alongside ci/template-baselines.json.
# Versions document provenance only; installed template content selects the adapter.
_REVIEWED_ADMIN_TEMPLATES = {
    "fieldset": ("includes/fieldset.html", {
        # Django 5.2.17, 6.0.8 and 6.1.1 respectively.
        "2d7ffc5f076e04ca370e640db8668ad2da0b328567b0c74c89a64e7c6fb353a9": "project_admin/fieldset_52.html",
        "c38e10942a0c43c967008822d9b2d60dea13ff1eac641dfc26f45045ec7f3fbb": "project_admin/fieldset_60.html",
        "cdcfa96ca6b4672d417f204f48aee1a176bfcf35891f187b7599246162a6f594": "project_admin/fieldset_61.html",
    }),
    "tabular": ("edit_inline/tabular.html", {
        # Django 5.2.17; the reviewed 6.0.8 and 6.1.1 templates are identical.
        "ef1b0d9b50be1e24e18f44c96571af7070202de3816eeb9746318c8aa5d6f1f7": "project_admin/tabular_52.html",
        "c86c726f3adcd10d5fdd82c6612977cf5f06338aecd08b4f7ee132b43b5dbbdc": "project_admin/tabular_60.html",
        # Django main 29d2c0ba: #36067 hides deletion controls without saved rows.
        "e8b6a57d0e5e1b455b45cfed3e8a302d24671564012966bd7a3cdfd81c4df8ae": "project_admin/tabular_62.html",
    }),
}


def _native_admin_template(relative_path):
    # Read the installed Django package directly, not our same-name overrides.
    # Recheck its content so a changed template cannot reuse a stale match.
    source = files("django.contrib.admin").joinpath("templates", "admin", relative_path)
    try:
        return source.read_text(encoding="utf-8"), str(source)
    except (OSError, UnicodeError) as error:
        raise template.TemplateSyntaxError(
            f"Cannot inspect native Django admin template admin/{relative_path} "
            f"at {source}: {error}"
        ) from error


@register.simple_tag(takes_context=True)
def project_nonce(context):
    """Preserve CSP without a template-tag dependency on the removable theme."""
    nonce = context.get("csp_nonce")
    return format_html('nonce="{}"', nonce) if nonce is not None else ""


@register.simple_tag
def project_admin_template(kind):
    """Choose only a reviewed native markup match, independently of its version."""
    if not isinstance(kind, str) or kind not in _REVIEWED_ADMIN_TEMPLATES:
        raise template.TemplateSyntaxError(
            f"Unknown project admin template kind {kind!r}; expected fieldset or tabular"
        )
    relative_path, reviewed = _REVIEWED_ADMIN_TEMPLATES[kind]
    native, origin = _native_admin_template(relative_path)
    signature = sha256(native.encode("utf-8")).hexdigest()
    adapter = reviewed.get(signature)
    if adapter is None:
        raise template.TemplateSyntaxError(
            f"Unreviewed native Django admin template admin/{relative_path} "
            f"at {origin}; sha256={signature}. Review the upstream change and "
            "its project_admin adapter before adding a signature; see UPSTREAM_DRIFT.md."
        )
    return adapter


@register.simple_tag
def project_label_tag(field):
    if not chinese_admin() or not field.is_readonly:
        return field.label_tag()
    # Readonly fields bypass BoundField and its form renderer. Copy the helper
    # and form so the original object, field data and other labels stay intact.
    localized = copy(field)
    localized.field = {**field.field, "label": chinese_label(field.field["label"])}
    localized.form = copy(field.form)
    localized.form.label_suffix = ""
    return localized.label_tag()
