"""Small cross-version helpers; never replace Django Admin's own templates."""
import json
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from django import template
from django.conf import settings
from django.contrib import admin
from django.contrib.admin.utils import get_fields_from_path
from django.contrib.admin.views.main import ALL_VAR, ERROR_FLAG, IS_FACETS_VAR, ORDER_VAR, PAGE_VAR, SEARCH_VAR
from django.middleware.csrf import get_token
from django.template.loader_tags import BLOCK_CONTEXT_KEY
from django.utils.crypto import salted_hmac
from django.utils.encoding import iri_to_uri
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import pgettext

from nova_admin.charts import validate_category_snapshot, validate_daily_snapshot
from nova_admin.icons import icon_names

register = template.Library()


@register.simple_tag
def nova_date_hierarchy_label(cl):
    """Read the configured field label, including related paths on Django 5.2."""
    return get_fields_from_path(cl.model, cl.date_hierarchy)[-1].verbose_name


@register.simple_tag
def nova_changelist_reset_url(cl):
    """Return to the unfiltered first page, keeping explicit sortable columns."""
    ordering = cl.params.get(ORDER_VAR, "")
    if not ordering:
        return "?"
    sortable = {
        str(index) for index, field in enumerate(cl.list_display)
        if (cl.sortable_by is None or field in cl.sortable_by) and cl.get_ordering_field(field)
    }
    columns = [value for value in ordering.split(".") if value.removeprefix("-") in sortable]
    return "?" + (f"{ORDER_VAR}={'.'.join(columns)}" if columns else "")


@register.simple_tag(takes_context=True)
def nova_show_pagination(context, cl):
    """Omit the stock count-only footer on an empty Nova workbench."""
    if (not context.get("nova_list_workbench") or not context.get("nova_admin_active")
            or not context.get("has_permission") or context.get("is_popup") or cl.result_count or cl.multi_page):
        return True
    stock_dir = Path(admin.__file__).parent / "templates/admin"
    # A second theme below Nova may supply the inherited pagination block.
    blocks = context.render_context.get(BLOCK_CONTEXT_KEY)
    parent = blocks.get_block("pagination") if blocks else None
    if not parent or Path(parent.origin.name) != stock_dir / "change_list.html":
        return True
    # Use Django's model → app → global lookup. A host template may offer
    # actions even on page one of an empty result set.
    app, model = cl.opts.app_label, cl.opts.model_name
    pagination = context.template.engine.select_template([
        f"admin/{app}/{model}/pagination.html", f"admin/{app}/pagination.html", "admin/pagination.html",
    ])
    return Path(pagination.origin.name) != stock_dir / "pagination.html"


@register.filter
def nova_workspace_url(value):
    """Accept host-built, root-relative paths and same-page query links."""
    if not isinstance(value, str) or not value.startswith(("/", "?")):
        return ""
    if "\\" in value or any(ord(char) < 32 for char in value):
        return ""
    return value if url_has_allowed_host_and_scheme(value, allowed_hosts=set()) else ""


@register.simple_tag
def nova_chart_data(snapshot):
    try:
        valid = validate_daily_snapshot(snapshot)
    except ValueError:
        return {}
    return {"snapshot": valid, "through": (date.fromisoformat(valid["end"]) - timedelta(days=1)).isoformat()}


@register.simple_tag
def nova_category_snapshot(snapshot):
    try:
        return validate_category_snapshot(snapshot)
    except ValueError:
        return None


@register.filter
def nova_navigation_app_current(app, path):
    """Locate a permitted app using its displayed destinations, including add-only menus."""
    path = iri_to_uri(path or "")
    if not path or not isinstance(app, dict):
        return False
    if app.get("app_url") and path == iri_to_uri(app["app_url"]):
        return True
    for model in app.get("models", []):
        for url in (model.get("admin_url"), model.get("add_url")):
            if url:
                url = iri_to_uri(url)
                if path == url or path.startswith(url.rstrip("/") + "/"):
                    return True
    return False


@register.filter
def nova_navigation_group_current(group, path):
    """Only open ancestors already present in this permission-filtered group."""
    return any(nova_navigation_app_current(app, path) for app in group.get("apps", []))


@register.simple_tag
def nova_message_groups(messages):
    """Consume current-response messages once, grouping by the real level only."""
    from django.contrib.messages import constants

    labels = {
        constants.DEBUG: ('debug', pgettext('Nova Admin', 'Debug')),
        constants.INFO: ('info', pgettext('Nova Admin', 'Information')),
        constants.SUCCESS: ('success', pgettext('Nova Admin', 'Success')),
        constants.WARNING: ('warning', pgettext('Nova Admin', 'Warning')),
        constants.ERROR: ('error', pgettext('Nova Admin', 'Error')),
    }
    groups = {}
    if messages is not None:
        for message in messages:
            level = getattr(message, 'level', None)
            key, label = labels.get(level, ('other', pgettext('Nova Admin', 'Message')))
            if key not in groups:
                groups[key] = {'key': key, 'label': label, 'messages': []}
            groups[key]['messages'].append(message)
    return list(groups.values())


@register.simple_tag(takes_context=True)
def nova_brand(context):
    """Resolve this AdminSite's identity without mutating the site instance."""
    from nova_admin.branding import brand_initial, normalize_brand_name
    from django.utils.translation import gettext

    config = context.get("nova_admin_branding") or {}
    name = (normalize_brand_name(config.get("name"))
            or normalize_brand_name(context.get("site_header"))
            or normalize_brand_name(context.get("site_title"))
            or gettext("Django administration"))
    return {"name": name, "initial": brand_initial(name)}


@register.simple_tag
def nova_icon(name, size=20, label='', stroke_width=None):
    """Render a bundled namespaced SVG, with an optional accessible label."""
    from nova_admin.icons import render_icon

    return render_icon(name, size=size, label=label, stroke_width=stroke_width)


@register.simple_tag(takes_context=True)
def nova_navigation_extensions(context):
    """Call optional bulk hooks once for this permission-filtered sidebar."""
    from nova_admin.navigation import extend_navigation

    return extend_navigation(nova_navigation_groups(context), context.get("request"))


@register.simple_tag(takes_context=True)
def nova_navigation_scope(context, site_index):
    """Opaque per-site/user preference scope, never an authorization token."""
    user = context.get("user")
    if not user or not user.is_authenticated or user.pk is None:
        return ""
    payload = json.dumps([str(site_index), user._meta.label_lower, str(user.pk)])
    return salted_hmac("nova_admin.navigation", payload, algorithm="sha256").hexdigest()


@register.simple_tag(takes_context=True)
def nova_action_selection(context, cl):
    """Scope a tab's selection to this login and the current filtered list."""
    request = context.get("request")
    user = getattr(request, "user", None)
    match = getattr(request, "resolver_match", None)
    if not user or not user.is_authenticated or user.pk is None or not match or not cl or cl.is_popup:
        return None
    presentation = {PAGE_VAR, ORDER_VAR, ALL_VAR, IS_FACETS_VAR, ERROR_FLAG, SEARCH_VAR,
                    getattr(cl, "nova_page_size_param", None)}
    filters = sorted((key, values) for key, values in request.GET.lists() if key not in presentation)
    # The CSRF secret rotates on login, including with signed-cookie sessions.
    # Only its keyed digest reaches the selection store.
    get_token(request)
    scope = [request.META["CSRF_COOKIE"], user._meta.label_lower, str(user.pk),
             match.namespace, request.path, cl.opts.label_lower, cl.query, filters]
    return {
        "scope": salted_hmac("nova_admin.action_selection.v1", json.dumps(scope), algorithm="sha256").hexdigest(),
        "max_fields": settings.DATA_UPLOAD_MAX_NUMBER_FIELDS,
    }


@register.simple_tag(takes_context=True)
def nova_nonce(context):
    """Honor Django 6.x CSP context without requiring 6.x tags on Django 5.2."""
    nonce = context.get("csp_nonce")
    return format_html('nonce="{}"', nonce) if nonce is not None else ""


@register.simple_tag(takes_context=True)
def nova_navigation_groups(context):
    """Organize only the AdminSite-provided permission-filtered applications.

    No model/site lookup, extra queries, permission changes or context mutation.
    Unknown/empty groups disappear; each visible app is assigned at most once.
    """
    available = context.get("available_apps") or []
    apps = []
    seen = set()
    for app in available:
        if not isinstance(app, dict):
            continue
        label = app.get("app_label")
        if isinstance(label, str) and label and app.get("models") and label not in seen:
            apps.append(app)
            seen.add(label)
    config = getattr(settings, "NOVA_ADMIN_NAV_GROUPS", None)
    if not isinstance(config, (list, tuple)) or not config:
        return [{"label": None, "apps": apps}] if apps else []
    by_label = {app["app_label"]: app for app in apps}
    assigned = set()
    groups = []
    # Count before permissions filter groups so a duplicate never changes owner.
    key_counts = Counter(
        group.get("key") for group in config
        if isinstance(group, dict) and isinstance(group.get("key"), str)
    )
    for group in config:
        if not isinstance(group, dict):
            continue
        label = group.get("label")
        members = group.get("apps")
        if not isinstance(label, str) or not label.strip() or not isinstance(members, (list, tuple)):
            continue
        visible = []
        for member in members:
            if isinstance(member, str) and member in by_label and member not in assigned:
                visible.append(by_label[member])
                assigned.add(member)
        if visible:
            result = {"label": label.strip(), "apps": visible}
            if isinstance(group.get("model_groups"), dict):
                result["model_groups"] = group["model_groups"]
            icon = group.get("icon")
            if isinstance(icon, str) and icon in icon_names():
                result["icon"] = icon
            key = group.get("key")
            if (isinstance(key, str) and
                    re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}", key) and
                    key_counts[key] == 1):
                result["key"] = key
            groups.append(result)
    remaining = [app for app in apps if app["app_label"] not in assigned]
    if remaining:
        groups.append({"label": pgettext("Nova Admin", "Other apps"), "apps": remaining})
    return groups


@register.filter
def nova_navigation_menus(group):
    """Split an app's permitted rows into ordered menus, preserving unlisted models."""
    definitions = group.get("model_groups", {})
    menus = []
    for app in group["apps"]:
        groups = definitions.get(app["app_label"])
        if not isinstance(groups, dict) or not groups:
            menus.append(app)
            continue
        available = {model["object_name"].lower(): model for model in app["models"]
                     if isinstance(model.get("object_name"), str)}
        assigned = set()
        for key, options in groups.items():
            if (not isinstance(options, dict) or not isinstance(key, str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", key)):
                continue
            label, names = options.get("label"), options.get("models")
            if not isinstance(label, str) or not label.strip() or not isinstance(names, (list, tuple)):
                continue
            models = [available.pop(name) for name in names if isinstance(name, str) and name in available]
            if models:
                assigned.update(model["object_name"] for model in models)
                menus.append({**app, "name": label.strip(), "models": models, "app_url": None,
                              "nova_menu_key": f"{app['app_label']}/{key}"})
        remaining = [model for model in app["models"] if model.get("object_name") not in assigned]
        if remaining:
            menus.append({**app, "models": remaining})
    return menus


@register.simple_tag(takes_context=True)
def nova_dashboard_menus(context, app):
    """Use the same section configuration for an application card or directory."""
    if not context.get("nova_admin_navigation") or app.get("nova_menu_key"):
        return [app]
    groups = nova_navigation_groups({"available_apps": [app]})
    return nova_navigation_menus(groups[0]) if groups else [app]
