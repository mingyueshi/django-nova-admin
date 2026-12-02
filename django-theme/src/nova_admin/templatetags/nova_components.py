"""Small workspace components that retain Django's form and widget contracts."""
from copy import copy, deepcopy
from datetime import date, datetime, time

from django import forms, template
from django.forms.boundfield import BoundField
from django.utils import formats, timezone
from django.utils.encoding import force_str
from django.utils.html import format_html
from django.utils.translation import gettext

from nova_admin.icons import render_icon
from nova_admin.templatetags.nova_tags import nova_workspace_url


register = template.Library()


@register.inclusion_tag("nova_admin/components/button.html")
def nova_button(label, variant="secondary", size="regular", type="button", href=None,
                icon="", icon_only=False, disabled=False, loading=False,
                name=None, value=None, id=None, form=None, extra_class=""):
    """Render an explicit native button or a safe workspace link, without JS."""
    if variant not in {"primary", "secondary", "danger", "text"}:
        raise ValueError("nova_button variant must be primary, secondary, danger or text")
    if size not in {"regular", "compact"}:
        raise ValueError("nova_button size must be regular or compact")
    if type not in {"button", "submit", "reset"}:
        raise ValueError("nova_button type must be button, submit or reset")
    label = "" if label is None else label
    if icon_only and not force_str(label).strip():
        raise ValueError("nova_button icon_only requires an accessible label")
    icon_html = render_icon(icon, size=16)
    if icon_only and not icon_html:
        raise ValueError("nova_button icon_only requires a bundled icon")
    is_link = href is not None
    url = nova_workspace_url(href) if is_link else ""
    return {"button": {
        "label": label, "variant": variant, "compact": size == "compact", "type": type,
        "is_link": is_link, "href": url, "icon": icon_html, "icon_only": icon_only,
        "disabled": bool(disabled or (is_link and not url)), "loading": loading,
        "name": name, "value": value, "id": id, "form": form, "extra_class": extra_class,
    }}


def _widgets(widget):
    """Include wrapped and compound native widgets without touching originals."""
    yield widget
    if hasattr(widget, "widget"):
        yield from _widgets(widget.widget)
    for child in getattr(widget, "widgets", ()):
        yield from _widgets(child)


def _readonly_value(bound):
    field = bound.field
    widgets = list(_widgets(field.widget))
    if isinstance(field, forms.FileField) or any(
        isinstance(widget, (forms.PasswordInput, forms.FileInput)) for widget in widgets
    ):
        # Never coerce a file or password to text, or turn it into a link.
        return "—"
    value = bound.value()
    if isinstance(field, forms.BooleanField):
        boolean = field.to_python(value)
        return gettext("Unknown") if boolean is None else gettext("Yes") if boolean else gettext("No")
    if value in field.empty_values:
        return "—"
    if hasattr(field, "choices"):
        values = value if isinstance(value, (list, tuple, set)) else [value]
        selected = {force_str(item) for item in values}
        labels = []
        for choice, label in field.choices:
            options = label if isinstance(label, (list, tuple)) else [(choice, label)]
            for option, text in options:
                if force_str(option) in selected:
                    labels.append(force_str(text))
        return ", ".join(labels) if labels else "—"
    if isinstance(value, datetime):
        return formats.localize(timezone.template_localtime(value))
    if isinstance(value, (date, time)):
        return formats.localize(value)
    if isinstance(value, (list, tuple)):
        return ", ".join(force_str(item) for item in value)
    return formats.localize(value)


@register.inclusion_tag("nova_admin/components/field.html")
def nova_field(field, readonly=False):
    """Render a BoundField; read-only presentation requires server-side disabling."""
    if not isinstance(field, BoundField):
        raise TypeError("nova_field requires a Django BoundField")
    if readonly and not field.field.disabled:
        raise ValueError("nova_field readonly=True requires field.disabled=True on the server")

    bound = copy(field)
    bound.field = copy(field.field)
    bound.field.widget = deepcopy(field.field.widget)
    bound.__dict__.pop("subwidgets", None)
    widgets = list(_widgets(bound.field.widget))
    passwords = [widget for widget in widgets if isinstance(widget, forms.PasswordInput)]
    for widget in passwords:
        # A host's opt-in render_value must not expose a secret through this component.
        widget.render_value = False
    if passwords:
        bound.field.show_hidden_initial = False
    if passwords or any(isinstance(widget, forms.FileInput) for widget in widgets):
        for widget in widgets:
            widget.attrs.pop("value", None)

    errors = copy(bound.errors)
    base_id = bound.field.widget.attrs.get("id") or bound.auto_id or "nova_" + bound.html_name
    errors.field_id = base_id
    help_id = base_id + "_helptext" if bound.help_text and not bound.is_hidden else ""
    error_id = base_id + "_error" if errors else ""
    references = list(dict.fromkeys(
        value for value in force_str(bound.field.widget.attrs.get("aria-describedby") or "").split()
        if value != base_id
    ))
    host_describedby = " ".join(references)
    references.extend(value for value in (help_id, error_id) if value)
    describedby = " ".join(dict.fromkeys(references))
    widget_describedby = host_describedby if bound.use_fieldset or bound.is_hidden else describedby
    if widget_describedby:
        bound.field.widget.attrs["aria-describedby"] = widget_describedby
    else:
        bound.field.widget.attrs.pop("aria-describedby", None)

    label = ""
    if bound.label and not bound.is_hidden and not readonly:
        contents = bound.label
        if bound.field.required and not bound.field.disabled:
            contents = format_html('{} <span class="nova-workspace__required" aria-hidden="true">*</span>', contents)
        if bound.use_fieldset:
            label = bound.legend_tag(contents=contents)
            if not (bound.field.widget.attrs.get("id") or bound.auto_id):
                label = format_html("<legend>{}</legend>", label)
        else:
            label = bound.label_tag(contents=contents)

    return {"component": {
        "field": bound, "errors": errors, "readonly": readonly and not bound.is_hidden,
        "readonly_value": _readonly_value(bound) if readonly and not bound.is_hidden else "",
        "widget": str(bound) if not readonly or bound.is_hidden else "",
        "help_id": help_id, "describedby": describedby, "label_id": base_id + "_label",
        "label": label, "checkbox": isinstance(bound.field.widget, forms.CheckboxInput),
    }}
