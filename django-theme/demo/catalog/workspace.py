"""Two read-only examples using the installed Nova workspace templates."""
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponseNotAllowed
from django.template.response import TemplateResponse
from django.urls import reverse

from .navigation import visible_products


def workspace_demo(request, owner, *, receipt=False):
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD"])
    if not owner.has_view_or_change_permission(request):
        raise PermissionDenied

    site = owner.admin_site
    request.current_app = site.name
    prefix = f"{site.name}:catalog_product_"
    context = {
        **site.each_context(request),
        "title": "操作回执示例" if receipt else "商品查询工作页",
        "workspace_eyebrow": "Nova 工作页 · 只读示例",
        "workspace_has_actions": True,
        "product_list_url": reverse(prefix + "changelist"),
        "lookup_url": reverse(prefix + "workspace"),
        "receipt_url": reverse(prefix + "workspace_receipt"),
    }
    if receipt:
        context.update(
            workspace_description="这是合成回执，用于展示状态、摘要和下一步。没有执行任何业务操作。",
            receipt_details=(
                {"label": "回执编号", "value": "DEMO-0001"},
                {"label": "执行模式", "value": "仅预览"},
                {"label": "数据写入", "value": "0 条"},
                {"label": "后续操作", "value": "返回商品查询"},
            ),
        )
        return TemplateResponse(request, "admin/catalog/product/workspace_receipt.html", context)

    query = request.GET.get("q", "").strip()[:120]
    rows = visible_products(request, owner, owner.get_queryset(request)).order_by("name", "pk")
    if query:
        rows = rows.filter(Q(name__icontains=query) | Q(sku__icontains=query))
    page = Paginator(rows, 12).get_page(request.GET.get("p", 1))
    query_params = request.GET.copy()
    query_params.clear()
    if query:
        query_params["q"] = query
    context.update(
        workspace_description="查询当前账号可见的商品。筛选不修改数据。",
        workspace_has_filters=True,
        workspace_has_results=bool(page.object_list),
        workspace_results_label="商品查询结果",
        page=page,
        query=query,
        query_params=query_params,
    )
    return TemplateResponse(request, "admin/catalog/product/workspace_lookup.html", context)
