"""Use Django's native widgets, inline formsets and save-as behavior."""
from django import forms
from django.contrib import admin
from django.contrib.contenttypes.admin import GenericTabularInline

from .models import CollectionStage, ContentNote, ProductCollection


class ProductCollectionForm(forms.ModelForm):
    class Meta:
        model = ProductCollection
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        featured = cleaned.get("featured_product")
        products = cleaned.get("products")
        if featured is not None and products is not None and featured not in products:
            self.add_error("featured_product", "主推商品须包含在专题商品中。")
        return cleaned


class CollectionStageInline(admin.StackedInline):
    model = CollectionStage
    extra = 1
    fieldsets = [
        (None, {"fields": ["title", ("position", "owner"), "due_on", "instructions"]}),
    ]


class ContentNoteInline(GenericTabularInline):
    model = ContentNote
    extra = 1
    fields = ["title", "body"]


@admin.register(ProductCollection)
class ProductCollectionAdmin(admin.ModelAdmin):
    form = ProductCollectionForm
    change_form_template = "admin/catalog/productcollection/change_form.html"
    list_display = ["title", "starts_on", "ends_on", "featured_product"]
    list_select_related = ["featured_product"]
    search_fields = ["title", "summary"]
    date_hierarchy = "starts_on"
    filter_vertical = ["products"]
    raw_id_fields = ["featured_product"]
    save_as = True
    fieldsets = [
        ("专题安排", {"fields": ["title", ("starts_on", "ends_on"), "summary"]}),
        ("商品选择", {"fields": ["products", "featured_product"]}),
    ]
    inlines = [CollectionStageInline, ContentNoteInline]
