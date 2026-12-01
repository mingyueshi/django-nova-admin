from decimal import Decimal
from django import forms
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404
from .common import admin_page, catalog_products, page, saved, save_revision
from .models import DemoSite


class PricingForm(forms.ModelForm):
    usd_rate = forms.DecimalField(label="美元折算率", min_value=Decimal("0.001"), max_digits=6, decimal_places=3)
    markup = forms.DecimalField(label="加价比例（%）", min_value=0, max_value=100, decimal_places=2)
    stale_hours = forms.IntegerField(label="报价滞后阈值（小时）", min_value=1, max_value=720)

    class Meta:
        model = DemoSite
        fields = ["usd_rate", "markup", "stale_hours"]


class AppearanceForm(forms.ModelForm):
    class Meta:
        model = DemoSite
        fields = ["theme", "maintenance"]
        labels = {"theme": "店铺模板", "maintenance": "显示维护公告"}


def site_editor(request, pk, section):
    sites = DemoSite.objects.order_by("pk")
    site = get_object_or_404(sites, pk=pk) if pk else sites.first()
    appearance = section == "sites"
    title = "站点预览" if appearance else "分组配置"
    if not site:
        return page(request, section, title, section)
    form = (AppearanceForm if appearance else PricingForm)(
        request.POST if request.method == "POST" else None, instance=site)
    sample = None
    preview = False
    if request.method == "POST":
        action = request.POST.get("action")
        if not pk or action not in ("preview", "save"):
            return HttpResponseBadRequest("请选择站点和操作。")
        if form.is_valid():
            if action == "save":
                save_revision(request, site, **form.cleaned_data)
                return saved(request, "site" if appearance else "setting", "已保存本站设置。", site.pk)
            preview = True
    if not form.is_bound or form.is_valid():
        sample = Decimal("50") * site.usd_rate * (1 + site.markup / 100)
    # Keep the submitted version across preview and validation errors.
    return page(request, section, title, section, sites=sites, site=site, form=form, sample=sample, preview=preview,
                listings=site.listings.filter(product__in=catalog_products(request)).select_related("product") if appearance else (),
                revision=request.POST.get("revision", site.revision))


@admin_page("sites", write=True)
def sites(request, pk=None):
    return site_editor(request, pk, "sites")


@admin_page("settings", write=True)
def settings(request, pk=None):
    return site_editor(request, pk, "settings")
