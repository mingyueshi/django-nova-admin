"""A product-ID checklist with explicit, replay-safe batches for one demo session."""
from urllib.parse import urlencode
from uuid import uuid4

from django.core import signing
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.http import Http404, HttpResponseNotAllowed, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import reverse

from .media import media_thumbnail
from .models import ProductReviewEntry
from .navigation import positive_id, visible_products


ACTIONS = {"done": "标记已核对", "todo": "退回待核对"}
MAX_SELECTED = 100


def read_selection(values):
    if len(values) > MAX_SELECTED:
        raise ValueError(f"每批最多可选择 {MAX_SELECTED} 条商品。")
    ids = {positive_id(value) for value in values}
    if None in ids:
        raise ValueError("商品 ID 无效，请重新选择。")
    return sorted(ids)


class ProductChecklist:
    def __init__(self, request, owner):
        self.request = request
        self.site = owner.admin_site
        self.url = reverse(f"{self.site.name}:catalog_product_checklist")
        self.entries = ProductReviewEntry.objects.filter(session_id=request.session.session_key, site=self.site.name)
        self.scope = visible_products(request, owner, owner.get_queryset(request)).distinct()
        fields = {getattr(field, "__name__", field) for field in owner.get_list_display(request)}
        self.show_name = "name" in fields
        self.show_sku = "sku" in fields
        self.show_image = "image_thumbnail" in fields
        self.show_status = bool({"status_badge", "status"} & fields)
        self.salt = f"catalog.checklist.{self.site.name}.{request.user.pk}.{request.session.session_key}"

    def listing_url(self, params, picked=()):
        query = dict(params)
        if picked:
            query["picked"] = ",".join(map(str, picked))
        return self.url + ("?" + urlencode(query) if query else "")

    def filtered(self, params):
        latest = self.entries.filter(product_id=OuterRef("pk")).order_by("-pk")
        rows = self.scope.annotate(is_reviewed=Coalesce(Subquery(latest.values("reviewed")[:1]), Value(False)))
        if term := params.get("q"):
            number = positive_id(term.removeprefix("#"))
            if number is not None or term.startswith("#"):
                rows = rows.filter(pk=number)
            else:
                condition = Q(pk__in=[])
                if self.show_name:
                    condition |= Q(name__icontains=term)
                if self.show_sku:
                    condition |= Q(sku__icontains=term)
                rows = rows.filter(condition)
        if state := params.get("state"):
            rows = rows.filter(is_reviewed=(state == "done"))
        return rows.order_by("-pk" if params.get("order") == "desc" else "pk")

    def render(self, template, title, params, **context):
        return TemplateResponse(self.request, f"admin/catalog/product/checklist/{template}.html", {
            **self.site.each_context(self.request), "title": title, "checklist_url": self.url,
            "return_url": self.listing_url(params), "filters": params, "show_status": self.show_status, **context,
        })

    def list_page(self, params, picked=(), error=""):
        rows = self.filtered(params)
        # Paged links carry explicit IDs. Remove stale choices before rendering them.
        picked = set(rows.filter(pk__in=picked).values_list("pk", flat=True)) if picked else set()
        page = Paginator(rows, 5).get_page(params.get("p"))
        items = []
        for obj in page:
            name = obj.name if self.show_name else f"商品 #{obj.pk}"
            items.append({
                "id": obj.pk, "name": name, "sku": obj.sku if self.show_sku else "",
                "image": media_thumbnail("product", obj.image_key, name) if self.show_image else "",
                "status": obj.get_status_display() if self.show_status else "",
                "reviewed": obj.is_reviewed, "selected": obj.pk in picked,
                "url": reverse(f"{self.site.name}:catalog_product_change", args=[obj.pk]),
            })
        def page_url(number):
            return self.listing_url({**params, "p": number}, sorted(picked))

        order = "asc" if params.get("order") == "desc" else "desc"
        actions = [{"key": key, "label": label, "primary": key == "done"} for key, label in ACTIONS.items()]
        latest = self.entries.filter(product_id__in=self.scope.values("pk")).order_by("-pk").values_list("batch", flat=True).first()
        return self.render("list", "商品核对清单", params, page=page, items=items, error=error, actions=actions,
                           workspace_description="按 ID、名称或 SKU 查找商品。可跨页勾选，核对结果仅在本次登录会话中保存。",
                           workspace_has_actions=bool(latest), recent_url=self.receipt_url(latest, params) if latest else "",
                           off_page=sorted(picked - {item["id"] for item in items}), selected_count=len(picked),
                           previous_url=page_url(page.previous_page_number()) if page.has_previous() else "",
                           next_url=page_url(page.next_page_number()) if page.has_next() else "",
                           sort_url=self.listing_url({**params, "order": order, "p": 1}, sorted(picked)))

    def preview(self, params):
        try:
            ids = read_selection(self.request.POST.getlist("selected"))
        except ValueError as exc:
            return self.list_page(params, error=str(exc))
        if not ids:
            return self.list_page(params, error="请先勾选要处理的商品。")
        target = self.request.POST.get("action")
        if target not in ACTIONS:
            return self.list_page(params, ids, error="请选择有效的批量操作。")
        rows = list(self.filtered(params).filter(pk__in=ids))
        if len(rows) != len(ids):
            return self.list_page(params, error="部分商品已不在当前可操作范围，请重新选择。")
        token = signing.dumps({"batch": str(uuid4()), "ids": ids, "target": target, "params": params},
                              salt=self.salt, compress=True)
        return self.render("confirm", "确认批量操作", params, rows=rows, show_name=self.show_name,
                           action_label=ACTIONS[target], target=target, token=token,
                           changing=sum(row.is_reviewed != (target == "done") for row in rows),
                           adjust_url=self.listing_url(params, ids))

    def receipt_url(self, batch, params):
        return reverse(f"{self.site.name}:catalog_product_review_receipt", args=[batch], query=params)

    def apply(self):
        try:
            data = signing.loads(self.request.POST.get("token", ""), salt=self.salt, max_age=1800)
        except signing.BadSignature:
            return self.list_page({}, error="这份确认单已失效，请重新选择商品。")
        batch, ids, target, params = data["batch"], data["ids"], data["target"], data["params"]
        receipt_url = self.receipt_url(batch, params)
        if self.entries.filter(batch=batch).exists():
            return HttpResponseRedirect(receipt_url)
        if self.filtered(params).filter(pk__in=ids).count() != len(ids):
            return self.list_page(params, error="商品权限或筛选结果已变化，本批未执行，请重新选择。")
        entries = [ProductReviewEntry(batch=batch, product_id=pk, reviewed=(target == "done"),
                                      session_id=self.request.session.session_key, site=self.site.name) for pk in ids]
        try:
            with transaction.atomic():
                ProductReviewEntry.objects.bulk_create(entries)
        except IntegrityError:
            # Two confirmations of the same preview are one batch.
            if not self.entries.filter(batch=batch).exists():
                return self.list_page(params, error="本批未写入，请刷新清单后重新选择。")
        return HttpResponseRedirect(receipt_url)

    def receipt(self, params, batch):
        entries = self.entries.filter(batch=batch, product_id__in=self.scope.values("pk")).select_related("product").order_by("product_id")
        rows = list(entries)
        if not rows:
            raise Http404
        return self.render("receipt", "批量操作回执", params, batch=batch, rows=rows, show_name=self.show_name,
                           action_label=ACTIONS["done" if rows[0].reviewed else "todo"])


def product_checklist(request, owner, batch=None):
    allowed = ["GET", "HEAD"] if batch else ["GET", "HEAD", "POST"]
    if request.method not in allowed:
        return HttpResponseNotAllowed(allowed)
    if not owner.has_view_or_change_permission(request):
        raise PermissionDenied
    request.current_app = owner.admin_site.name
    checklist = ProductChecklist(request, owner)
    params = {}
    if term := request.GET.get("q", "").strip()[:120]:
        params["q"] = term
    if request.GET.get("state") in ACTIONS:
        params["state"] = request.GET["state"]
    if request.GET.get("order") == "desc":
        params["order"] = "desc"
    if p := positive_id(request.GET.get("p", "")):
        params["p"] = p
    if batch:
        return checklist.receipt(params, batch)
    if request.method == "POST":
        return checklist.apply() if request.POST.get("stage") == "apply" else checklist.preview(params)
    try:
        picked = read_selection(request.GET["picked"].split(",")) if request.GET.get("picked") else []
    except ValueError as exc:
        return checklist.list_page(params, error=str(exc))
    return checklist.list_page(params, picked)
