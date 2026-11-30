"""Read-only workspace examples on the current ModelAdmin and AdminSite."""
from django import forms
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponseNotAllowed
from django.template.response import TemplateResponse
from django.urls import reverse

from .models import Product
from .navigation import positive_id, visible_products


class ProductFilters(forms.Form):
    q = forms.CharField(
        label="商品名或 SKU", required=False, max_length=120,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "商品名、SKU 或 #ID"}),
    )
    status = forms.ChoiceField(
        label="商品状态", required=False, choices=[("", "全部状态"), *Product.Status.choices],
    )


# These are synthetic receipts. The inventory import demonstrates persisted results.
RECEIPTS = {
    "success": ("预览已完成", "success", "两条示例记录均已通过校验。"),
    "partial": ("部分记录通过", "warning", "一条示例记录通过校验，另一条缺少 SKU。"),
    "failed": ("预览失败", "danger", "示例文件缺少库存字段，请核对表头。"),
    "pending": ("结果待确认", "info", "尚未收到示例回执，当前无法确认处理结果。"),
}


def receipt_context(request, lookup_name, receipt_name, filters):
    # Rebuild from accepted filters, never use a client-provided return URL.
    back = filters.copy()
    number = request.GET.get("p", "")
    if number.isascii() and number.isdecimal() and len(number) <= 16 and int(number) > 1:
        back["p"] = int(number)
    outcome = request.GET.get("outcome", "success")
    if outcome not in RECEIPTS:
        outcome = "success"
    heading, tone, message = RECEIPTS[outcome]
    return dict(
        workspace_description="合成回执示例。切换结果可查看不同回执，所有示例均未写入数据。",
        return_url=reverse(lookup_name, query=back),
        heading=heading, tone=tone, message=message,
        outcomes=[
            {"label": example[0], "current": key == outcome,
             "url": reverse(receipt_name, query={**back, "outcome": key})}
            for key, example in RECEIPTS.items()
        ],
        receipt_details=(
            {"label": "回执编号", "value": "DEMO-0001"},
            {"label": "执行模式", "value": "仅预览"},
            {"label": "数据写入", "value": "0 条"},
        ),
    )


def workspace_demo(request, owner, *, receipt=False):
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD"])
    if not owner.has_view_or_change_permission(request):
        raise PermissionDenied

    site = owner.admin_site
    request.current_app = site.name
    prefix = f"{site.name}:catalog_product_"
    lookup_name = prefix + "workspace"
    receipt_name = prefix + "workspace_receipt"
    form = ProductFilters({
        "q": request.GET.get("q", "").strip()[:120],
        "status": request.GET.get("status", ""),
    })
    valid = form.is_valid()
    filters = {key: value for key, value in form.cleaned_data.items() if value}
    context = {
        **site.each_context(request),
        "title": "操作回执示例" if receipt else "商品查询工作页",
        "workspace_eyebrow": "Nova 工作页 · 只读示例",
        "workspace_has_actions": True,
        "product_list_url": reverse(prefix + "changelist"),
        "lookup_url": reverse(lookup_name),
    }
    if receipt:
        context.update(receipt_context(request, lookup_name, receipt_name, filters))
        return TemplateResponse(request, "admin/catalog/product/workspace_receipt.html", context)

    rows = owner.get_queryset(request)
    if query := filters.get("q"):
        if query.startswith("#") and (pk := positive_id(query[1:])) is not None:
            rows = rows.filter(pk=pk)
        else:
            rows = rows.filter(Q(name__icontains=query) | Q(sku__icontains=query))
    if status := filters.get("status"):
        rows = rows.filter(status=status)
    rows = visible_products(request, owner, rows) if valid else rows.none()
    page = Paginator(rows.order_by("name", "pk"), 12).get_page(request.GET.get("p", 1))
    lookup_state = filters.copy()
    if page.number > 1:
        lookup_state["p"] = page.number
    applied = []
    for key, value in filters.items():
        shown = Product.Status(value).label if key == "status" else value
        remaining = {name: term for name, term in filters.items() if name != key}
        applied.append({"label": f"{form.fields[key].label} · {shown}",
                        "remove_url": reverse(lookup_name, query=remaining)})
    context.update(
        workspace_description="查询当前账号可见的商品。筛选不修改数据。",
        workspace_has_filters=True,
        workspace_filters_collapsible=True,
        workspace_filters_open=bool(filters) or not valid,
        workspace_has_results=bool(page.object_list),
        workspace_results_label="商品查询结果",
        receipt_url=reverse(receipt_name, query=lookup_state),
        filter_form=form, applied=applied, clear_url=reverse(lookup_name) if filters or not valid else "",
        page=page, page_label=f"第 {page.number} / {page.paginator.num_pages} 页",
        previous_url=reverse(lookup_name, query={**filters, "p": page.previous_page_number()}) if page.has_previous() else "",
        next_url=reverse(lookup_name, query={**filters, "p": page.next_page_number()}) if page.has_next() else "",
    )
    return TemplateResponse(request, "admin/catalog/product/workspace_lookup.html", context)
