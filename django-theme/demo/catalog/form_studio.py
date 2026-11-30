"""Editable, session-local examples for the catalog workspace."""
from datetime import timedelta
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseNotAllowed, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone

from .media import media_thumbnail


SAMPLES = (("0", "Halo 无线键盘"), ("1", "Grid 桌面收纳盒"), ("4", "Orbit 折叠支架"))
CHANNELS = (("home", "商城首页"), ("store", "门店展台"), ("member", "会员专区"))
PAGES = {"draft": "陈列草稿", "budget": "费用测算", "preview": "方案预览"}
EXAMPLE_COSTS = (
    {"item": "陈列台卡", "quantity": 12, "price": "15.00"},
    {"item": "商品摄影", "quantity": 1, "price": "360.00"},
)


class DisplayDraft(forms.Form):
    title = forms.CharField(label="展示标题", max_length=48)
    description = forms.CharField(label="陈列文案", max_length=180, widget=forms.Textarea(attrs={"rows": 3}))
    sample = forms.ChoiceField(label="主推样品", choices=SAMPLES)
    channels = forms.MultipleChoiceField(label="投放位置", choices=CHANNELS, widget=forms.CheckboxSelectMultiple)
    start = forms.DateField(label="开始日期", widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    end = forms.DateField(label="结束日期", widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["end"] < data["start"]:
            self.add_error("end", "结束日期须等于或晚于开始日期。")
        return data


class CostLine(forms.Form):
    item = forms.CharField(label="费用项目", max_length=40, widget=forms.TextInput(attrs={"placeholder": "项目名称"}))
    quantity = forms.IntegerField(label="数量", min_value=1, max_value=999)
    price = forms.DecimalField(label="含税单价（元）", min_value=Decimal("0"), max_digits=8, decimal_places=2)


CostLines = forms.formset_factory(CostLine, extra=6, min_num=1, max_num=6, absolute_max=6,
                                  validate_min=True, validate_max=True, can_delete=True)


def form_studio(request, owner, page):
    allowed = ["GET", "HEAD"] if page == "preview" else ["GET", "HEAD", "POST"]
    if request.method not in allowed:
        return HttpResponseNotAllowed(allowed)
    if not owner.has_view_or_change_permission(request):
        raise PermissionDenied

    site = owner.admin_site
    request.current_app = site.name
    urls = {key: reverse(f"{site.name}:catalog_product_studio_{key}") for key in PAGES}
    prefix = f"catalog.form-studio.{site.name}.{request.user.pk}."
    today = timezone.localdate()
    draft = request.session.get(prefix + "draft") or {
        "title": "桌面焕新计划", "description": "为日常工作留出清爽桌面，从一把无线键盘开始。",
        "sample": "0", "channels": ["home", "store"],
        "start": today.isoformat(), "end": (today + timedelta(days=13)).isoformat(),
    }
    costs = request.session.get(prefix + "budget", EXAMPLE_COSTS)
    post = request.POST if request.method == "POST" else None
    form = DisplayDraft(post, initial=draft) if page == "draft" else None
    lines = CostLines(post, initial=costs, prefix="cost") if page == "budget" else None

    if post is not None:
        if form is not None and form.is_valid():
            data = form.cleaned_data
            request.session[prefix + "draft"] = {**data, "start": data["start"].isoformat(), "end": data["end"].isoformat()}
            messages.success(request, "陈列草稿已保存。")
            return HttpResponseRedirect(urls["preview"])
        if lines is not None and lines.is_valid():
            request.session[prefix + "budget"] = [
                {"item": row["item"], "price": format(row["price"], ".2f"), "quantity": row["quantity"]}
                for row in lines.cleaned_data if row and not row.get("DELETE")
            ]
            messages.success(request, "费用预算已保存。")
            return HttpResponseRedirect(urls["preview"])

    amounts = [{**line, "subtotal": Decimal(line["price"]) * line["quantity"]} for line in costs]
    samples = [{"key": key, "label": label, "image": media_thumbnail("product", key, label)} for key, label in SAMPLES]
    card = draft
    if form is not None and form.is_bound:
        card = {field.name: field.value() for field in form}
    selected = next((sample for sample in samples if sample["key"] == card["sample"]), None)
    context = {
        **site.each_context(request), "title": PAGES[page], "urls": urls,
        "workspace_description": {
            "draft": "编排主推样品、展示文案和投放时间。保存后可在本次登录会话中继续编辑。",
            "budget": "按项目估算本次陈列的投入，保存后可在方案预览中核对明细。",
            "preview": "核对陈列内容、投放排期和费用明细。",
        }[page],
        "studio_nav": [{"label": label, "url": urls[key], "current": key == page} for key, label in PAGES.items()],
        "form": form, "lines": lines, "card": card, "samples": samples, "selected": selected,
        "placements": [label for key, label in CHANNELS if key in (card["channels"] or [])],
        "saved_draft": prefix + "draft" in request.session, "saved_budget": prefix + "budget" in request.session,
        "costs": amounts, "total": sum(line["subtotal"] for line in amounts),
    }
    if form is not None:
        context["content_fields"] = [form["title"], form["sample"], form["description"]]
        context["schedule_fields"] = [form["channels"], form["start"], form["end"]]
    return TemplateResponse(request, f"admin/catalog/product/studio/{page}.html", context)
