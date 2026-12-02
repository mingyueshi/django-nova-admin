from datetime import timedelta
from decimal import Decimal
from django import forms
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404
from .common import admin_page, catalog_products, page, save_revision, saved
from .models import Batch, DemoSite, Feed, Quote


class PriceFilterForm(forms.Form):
    """Render accepted query values; the view retains its existing filtering/404 contract."""

    q = forms.CharField(label="商品名或 SKU", required=False, max_length=120,
                        widget=forms.TextInput(attrs={"type": "search", "placeholder": "如 Halo 或 KEYBOARD"}))
    site = forms.ChoiceField(label="折算站点", required=False)

    def __init__(self, *, q, site, sites):
        super().__init__(initial={"q": q, "site": site.domain if site else ""})
        self.fields["site"].choices = [(item.domain, item.name) for item in sites]


@admin_page("prices")
def prices(request):
    q = request.GET.get("q", "").strip()[:120]
    products = catalog_products(request).filter(quote__isnull=False).distinct().order_by("pk")
    if q:
        products = products.filter(Q(name__icontains=q) | Q(sku__icontains=q))
    sku = request.GET.get("sku")
    product = get_object_or_404(products, sku=sku) if sku else products.first()
    sites = DemoSite.objects.order_by("pk")
    domain = request.GET.get("site")
    site = get_object_or_404(sites, domain=domain) if domain else sites.first()
    offers = []
    if product and site:
        for feed in Feed.objects.order_by("pk"):
            quote = Quote.objects.filter(batch__feed=feed, product=product).exclude(batch__kind="trial").select_related("batch").order_by("-batch__created_at", "-pk").first()
            amount = quote.amount if quote else None
            rate = site.usd_rate if feed.currency == "USD" else Decimal(1)
            stale = quote and quote.batch.created_at - quote.sampled_at >= timedelta(hours=site.stale_hours)
            local = amount * rate if amount is not None else None
            difference = local - product.price if local is not None and feed.metric == "最低在售价" else None
            offers.append({"feed": feed, "quote": quote, "local": local, "difference": difference,
                           "state": "缺报价" if amount is None else "采样滞后" if stale else "正常"})
    filter_form = PriceFilterForm(q=q, site=site, sites=sites)
    return page(request, "prices", "多来源比价", "prices", q=q, products=products[:50], product=product,
                offers=offers, site=site, sites=sites, filter_form=filter_form)


@admin_page("plans")
def batch(request, pk):
    record = get_object_or_404(Batch.objects.select_related("feed"), pk=pk)
    rows = record.quotes.filter(product__in=catalog_products(request)).select_related("product").order_by("product_id")
    return page(request, "batch", f"采样回执 #{pk}", "plans", batch=record, rows=rows)


@admin_page("plans", write=True)
def plans(request, pk=None):
    feeds = Feed.objects.order_by("pk")
    plan = get_object_or_404(feeds, pk=pk) if pk else feeds.first()
    if request.method == "POST":
        if not pk:
            return HttpResponseBadRequest("请选择计划。")
        action = request.POST.get("action")

        with transaction.atomic():
            if action == "pause" and plan.active:
                save_revision(request, plan, active=False)
            elif action == "resume" and plan.tested and not plan.active:
                save_revision(request, plan, active=True)
            elif action == "trial" or (action == "cycle" and plan.active):
                cursor = plan.cursor + int(action == "cycle")
                save_revision(request, plan, tested=True, cursor=cursor)
                offers = list(plan.offers.order_by("product_id"))
                if not offers:
                    transaction.set_rollback(True)
                    return HttpResponseBadRequest("请先为此来源添加报价。")
                run = Batch.objects.create(feed=plan, kind=action, cursor=cursor)
                Quote.objects.bulk_create([
                    Quote(batch=run, product_id=offer.product_id, amount=offer.amount,
                          sampled_at=offer.sampled_at, note=offer.note) for offer in offers
                ])
                return saved(request, "batch", "已按来源报价生成采集快照。", run.pk)
            else:
                return HttpResponseBadRequest("当前状态不支持此操作。")
        return saved(request, "plan", "计划状态已更新。", plan.pk)
    return page(request, "plans", "采集计划", "plans", feeds=feeds, plan=plan,
                runs=plan.batches.all()[:25] if plan else [])
