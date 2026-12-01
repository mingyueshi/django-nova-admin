from django.contrib import admin
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404

from catalog.category_tree import TreeScope
from catalog.models import Category, Product
from catalog.navigation import positive_id
from .common import admin_page, catalog_products, page


@admin_page("catalogue")
def catalogue(request):
    categories = admin.site.get_model_admin(Category)
    tree = TreeScope(request, categories, categories.get_queryset(request)) if categories.has_view_or_change_permission(request) else None
    branch = request.GET.get("branch", "")
    selected = None
    products = catalog_products(request)
    if branch:
        selected = tree.nodes.get(positive_id(branch)) if tree else None
        if selected is None:
            raise Http404
        # Walk only the visible subtree, including its root.
        parent_ids = set()
        stack = [selected.pk]
        children = {}
        for node in tree.nodes.values():
            children.setdefault(node.parent_id, []).append(node.pk)
        while stack:
            pk = stack.pop()
            if pk not in parent_ids:
                parent_ids.add(pk)
                stack.extend(children.get(pk, []))
        products = products.filter(category_id__in=parent_ids)
    q = request.GET.get("q", "").strip()[:120]
    status = request.GET.get("status", "")
    if q:
        products = products.filter(Q(name__icontains=q) | Q(sku__icontains=q))
    if status:
        products = products.filter(status=status)
    results = Paginator(products.order_by("name", "pk"), 12).get_page(request.GET.get("p"))
    return page(request, "catalogue", "分类选品", "catalogue", rows=tree.rows() if tree else [],
                selected=selected, q=q, status=status, choices=Product.Status.choices, results=results)
