from functools import cached_property

from django.apps import apps
from django.contrib import admin
from django.contrib.admin.views.main import ChangeList
from django import forms
from django.core.exceptions import PermissionDenied
from django.db import router, transaction
from django.db.models import F
from django.http import Http404, HttpResponse, HttpResponseRedirect
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils import timezone
from nova_admin.columns import ColumnPreferencesMixin
from .models import Category, MemberProfile, NewsItem, Product, ProductPublicationRequest, ProductVariant, Tag
from .category_tree import can_view_tree, category_tree, edit_category_tree, update_category_tree
from .analysis import product_analysis
from .batch_tasks import publication_task_action, product_batch_tasks
from .charts import ProductActivityDayFilter, can_chart_status
from .checklist import product_checklist
from .media import DemoMediaAdminMixin
from .navigation import positive_id, visible_products
from .notifications import product_notifications
from .pagination import BoundedPaginationAdminMixin
from .product_board import can_view_board, product_publication, product_status_board
from .product_names import ProductNameConflict, ProductNameForm
from .publication import PublicationConflict, lock_status
from .publication_calendar import publication_calendar
from .recycle_bin import can_view_recycle_bin, product_recycle_bin, restore_product
from .workspace import workspace_demo
from .form_studio import form_studio
from .component_demo import component_demo
from .product_csv import CSV_ACTIONS, MAX_EXPORT_ROWS, can_export_products, export_products, product_csv_action


class CategoryChangeList(ChangeList):
    def get_filters_params(self, params=None):
        filters = super().get_filters_params(params)
        filters.pop("view", None)
        return filters


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ["name"]}
    change_list_template = "admin/catalog/category/change_list.html"
    change_form_template = "admin/catalog/category/change_form.html"
    fields = ("name", "slug")

    def get_urls(self):
        def wrap(view):
            wrapped = self.admin_site.admin_view(view)
            wrapped.model_admin = self
            return wrapped

        return [
            path("tree/", wrap(self.tree_view), name="catalog_category_tree"),
            path("tree/<int:pk>/", wrap(self.edit_tree_view), name="catalog_category_tree_edit"),
            path("tree/<int:pk>/update/", wrap(self.update_tree_view), name="catalog_category_tree_update"),
            *super().get_urls(),
        ]

    def tree_view(self, request):
        return category_tree(request, self)

    def edit_tree_view(self, request, pk):
        return edit_category_tree(request, self, pk)

    def update_tree_view(self, request, pk):
        return update_category_tree(request, self, pk)

    def get_changelist(self, request, **kwargs):
        return CategoryChangeList

    def changelist_view(self, request, extra_context=None):
        show_tree = can_view_tree(request, self)
        if show_tree and request.method in ("GET", "HEAD") and not request.GET:
            return HttpResponseRedirect(reverse("admin:catalog_category_tree", current_app=self.admin_site.name))
        return super().changelist_view(request, {**(extra_context or {}), "show_category_tree": show_tree})

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        if change and not context.get("is_popup") and can_view_tree(request, self):
            context["show_category_tree"] = True
            if self.has_change_permission(request) and self.has_change_permission(request, obj):
                parent = self.get_object(request, str(obj.parent_id)) if obj.parent_id is not None else None
                context["can_adjust_category_position"] = obj.parent_id is None or (
                    parent is not None and self.has_view_or_change_permission(request, parent)
                    and self.has_change_permission(request, parent)
                )
        return super().render_change_form(request, context, add, change, form_url, obj)

    def save_model(self, request, obj, form, change):
        if change:
            # A concurrent tree move must survive an ordinary rename.
            obj.save(update_fields=self.fields)
        else:
            super().save_model(request, obj, form, change)


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ["name"]}


class VariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 1


@admin.register(Product)
class ProductAdmin(ColumnPreferencesMixin, BoundedPaginationAdminMixin, DemoMediaAdminMixin, admin.ModelAdmin):
    form = ProductNameForm
    nova_preference_columns = ("image_thumbnail", "sku", "price", "stock", "status_badge", "updated_at")
    change_list_template = "admin/catalog/product/change_list.html"
    list_display = ["name", "image_thumbnail", "sku", "price", "stock", "status_badge", "featured", "updated_at", "id"]
    list_editable = ["stock", "featured"]
    search_fields = ["name", "sku"]
    search_help_text = "搜索商品名称或 SKU，输入 #ID 精确定位"
    list_filter = [ProductActivityDayFilter, "status"]
    readonly_fields = ["updated_at"]
    autocomplete_fields = ["category"]
    filter_horizontal = ["tags"]
    fieldsets = [
        ("商品信息", {"fields": ["name", "name_en", "sku", "image_key", "category", "tags"]}),
        ("价格与库存", {"fields": [("price", "stock"), "status", "featured"]}),
        ("维护信息", {"fields": ["updated_at"], "classes": ["collapse"]}),
    ]
    inlines = [VariantInline]
    actions = ["publish_products"]
    list_per_page = 20

    def get_urls(self):
        def admin_view(view):
            wrapped = self.admin_site.admin_view(view)
            wrapped.model_admin = self
            return wrapped

        stock_urls = []
        if apps.is_installed("stock_import"):
            from stock_import.views import import_urls
            stock_urls = import_urls(self)
        return [
            *stock_urls,
            path("analysis/", admin_view(self.analysis_view), name="catalog_product_analysis"),
            path("workspace/", admin_view(self.workspace_view), name="catalog_product_workspace"),
            path("workspace/components/", admin_view(self.components_view), name="catalog_product_components"),
            path("workspace/checklist/", admin_view(self.checklist_view), name="catalog_product_checklist"),
            path("workspace/checklist/receipts/<uuid:batch>/", admin_view(self.checklist_view), name="catalog_product_review_receipt"),
            path("workspace/forms/", admin_view(self.form_studio_view), {"page": "draft"}, name="catalog_product_studio_draft"),
            path("workspace/forms/budget/", admin_view(self.form_studio_view), {"page": "budget"}, name="catalog_product_studio_budget"),
            path("workspace/forms/preview/", admin_view(self.form_studio_view), {"page": "preview"}, name="catalog_product_studio_preview"),
            path("workspace/receipt/", admin_view(self.workspace_receipt_view), name="catalog_product_workspace_receipt"),
            path("notifications/", admin_view(self.notifications_view), name="catalog_product_notifications"),
            path("batch-tasks/", admin_view(self.batch_tasks_view), name="catalog_product_batch_tasks"),
            path("batch-tasks/<uuid:task_id>/", admin_view(self.batch_tasks_view), name="catalog_product_batch_task"),
            path("status-board/", admin_view(self.status_board_view), name="catalog_product_status_board"),
            path("recycle-bin/", admin_view(self.recycle_bin_view), name="catalog_product_recycle_bin"),
            path("recycle-bin/<int:entry_id>/restore/", admin_view(self.restore_view), name="catalog_product_restore"),
            path("publication-calendar/", admin_view(self.publication_calendar_view), name="catalog_product_publication_calendar"),
            path("<int:product_id>/publication/", admin_view(self.publication_view), name="catalog_product_publication"),
            *super().get_urls(),
        ]

    def get_queryset(self, request):
        if getattr(request, "product_recycle_bin", False):
            return Product.all_objects.filter(recycle_entry__isnull=False)
        return super().get_queryset(request)

    def notifications_view(self, request):
        return product_notifications(request, self)

    def analysis_view(self, request):
        return product_analysis(request, self)

    def workspace_view(self, request):
        return workspace_demo(request, self)

    def components_view(self, request):
        return component_demo(request, self)

    def checklist_view(self, request, batch=None):
        return product_checklist(request, self, batch)

    def get_search_results(self, request, queryset, search_term):
        term = search_term.strip()
        if term.startswith("#") and (pk := positive_id(term[1:])) is not None:
            return queryset.filter(pk=pk), False
        return super().get_search_results(request, queryset, search_term)

    def form_studio_view(self, request, page):
        return form_studio(request, self, page)

    def workspace_receipt_view(self, request):
        return workspace_demo(request, self, receipt=True)

    def batch_tasks_view(self, request, task_id=None):
        return product_batch_tasks(request, self, task_id)

    def recycle_bin_view(self, request):
        return product_recycle_bin(request, self)

    def restore_view(self, request, entry_id):
        return restore_product(request, self, entry_id)

    def has_restore_permission(self, request, obj=None):
        return request.user.has_perm("catalog.restore_product")

    def get_deleted_objects(self, objs, request):
        # Only products move to the bin. Related objects need neither deletion nor delete permission.
        names = []
        for product in objs:
            if not self.has_view_or_change_permission(request, product) or not self.has_delete_permission(request, product):
                raise PermissionDenied
            names.append(str(product))
        return names, {self.opts.verbose_name_plural: len(names)}, set(), []

    def delete_model(self, request, obj):
        if not obj.delete()[0]:
            raise Http404("商品已移入回收站。")

    def delete_queryset(self, request, queryset):
        # The native action already materialized and authorized these products for its audit log.
        # A row which starts matching a select-across filter later must not join this deletion.
        selected = {product.pk for product in queryset}
        moved, _ = queryset.filter(pk__in=selected).delete()
        if moved != len(selected):
            raise Http404("所选商品已变化，请刷新列表。")

    def response_action(self, request, queryset, *args, **kwargs):
        # Django logs bulk deletions before delete_queryset. Commit both together.
        if "delete_selected" in request.POST.getlist("action"):
            with transaction.atomic(using=router.db_for_write(Product)):
                return super().response_action(request, queryset, *args, **kwargs)
        return super().response_action(request, queryset, *args, **kwargs)

    def publication_calendar_view(self, request):
        return publication_calendar(request, self)

    def publication_view(self, request, product_id):
        return product_publication(request, self, product_id)

    def has_approve_permission(self, request, obj=None):
        return request.user.has_perm("catalog.approve_product")

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        if obj is None or self.has_change_permission(request, obj):
            return fieldsets
        return [(label, {**opts, "fields": [
            "image_thumbnail" if field == "image_key" else field for field in opts["fields"]
        ]}) for label, opts in fieldsets]

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        status = form.base_fields.get("status")
        if status is not None:
            current = obj.status if obj is not None else Product.Status.DRAFT
            pending = obj is not None and obj.publication_requests.filter(result=ProductPublicationRequest.Result.PENDING).exists()
            status.choices = [(value, label) for value, label in Product.Status.choices
                              if value == current or (not pending and value != Product.Status.ACTIVE)]
            status.show_hidden_initial = True
            status.help_text = "上架请在商品状态看板提交审批。" if not pending else "正在审批上架，商品保留为草稿。"
        return form

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except PublicationConflict:
            return HttpResponse("商品状态或上架申请已变化，请重新打开商品。", status=409)
        except ProductNameConflict:
            return HttpResponse("商品名称已变化，请重新打开商品并核对中英文名称。", status=409)

    def save_model(self, request, obj, form, change):
        if not change:
            return super().save_model(request, obj, form, change)
        if getattr(form, "copy_name", False):
            products = self.get_queryset(request).using(router.db_for_write(Product))
            reviewed = products.filter(pk=obj.pk, name=form.initial["name"], name_en=form.initial["name_en"])
            if not reviewed.update(name_en=F("name_en")):
                raise ProductNameConflict
        fields = [field.name for field in obj._meta.concrete_fields
                  if field.name in form.changed_data and not field.primary_key and field.name != "status"]
        if "status" in form.changed_data and obj.status != form.initial.get("status"):
            products = self.get_queryset(request).using(router.db_for_write(Product)).filter(pk=obj.pk)
            previous = request.POST.get(form.add_initial_prefix("status"), form.initial["status"])
            if (not lock_status(products, previous)
                    or obj.publication_requests.filter(result=ProductPublicationRequest.Result.PENDING).exists()):
                raise PublicationConflict
            fields.append("status")
        # Updating only edited fields also preserves concurrent approvals and translations.
        obj.save(update_fields=[*fields, "updated_at"])

    def status_board_view(self, request):
        return product_status_board(request, self)

    def get_changelist(self, request, **kwargs):
        base = super().get_changelist(request, **kwargs)
        if "status__exact" in request.GET and not can_chart_status(request, self):
            raise PermissionDenied
        if "stock__exact" in request.GET and "stock" not in self.get_list_display(request):
            raise PermissionDenied
        # Plain list actions must validate the entire submitted selection, including
        # objects whose permissions changed since the page was rendered.
        if (request.method == "POST" and "status__exact" not in request.GET
                and ProductActivityDayFilter.parameter_name not in request.GET):
            return base

        class VisibleProductChangeList(base):
            @cached_property
            def visible_scope(self):
                return visible_products(request, self.model_admin, self.root_queryset).distinct()

            def get_queryset(self, request, *args, **kwargs):
                # Scope the root before Django computes rows, totals and optional facets.
                self.root_queryset = self.visible_scope
                return super().get_queryset(request, *args, **kwargs)

        return VisibleProductChangeList

    def get_changelist_instance(self, request):
        zone = timezone.get_current_timezone()
        if ProductActivityDayFilter.parameter_name in request.GET:
            zone = ProductActivityDayFilter.signed_window(request).zone
        with timezone.override(zone):
            cl = super().get_changelist_instance(request)
            if request.method == "POST" and "_save" in request.POST and self.has_change_permission(request):
                # Bind the hidden IDs to this site's current filtered page, including its signed day.
                request.product_edit_page_ids = list(cl.result_list.values_list("pk", flat=True))
        return cl

    def get_changelist_formset(self, request, **kwargs):
        owner = self
        displayed = self.get_list_display(request)
        page_ids = getattr(request, "product_edit_page_ids", None)

        class ProductListFormSet(forms.BaseModelFormSet):
            def __init__(self, *args, **options):
                super().__init__(*args, **options)
                if self.is_bound and page_ids is not None:
                    # Narrow Django's submitted-object queryset before it resolves the forms.
                    queryset = self.queryset if self.queryset is not None else owner.get_queryset(request)
                    self.queryset = queryset.filter(pk__in=page_ids)

            def add_fields(self, form, index):
                super().add_fields(form, index)
                if self.is_bound:
                    identity = form.fields[owner.opts.pk.name]
                    identity.queryset = self.get_queryset()
                row_editable = owner.has_change_permission(request, form.instance)
                for name in owner.list_editable:
                    if not row_editable or name not in displayed:
                        if self.is_bound and form.add_prefix(name) in form.data:
                            raise PermissionDenied
                        form.fields.pop(name, None)
                if "stock" in form.fields:
                    form.fields["stock"].widget.attrs["aria-label"] = f"{form.instance.name} 库存"

        return super().get_changelist_formset(request, formset=ProductListFormSet, **kwargs)

    def changelist_view(self, request, extra_context=None):
        if request.method == "POST" and CSV_ACTIONS.intersection(request.POST):
            return export_products(request, self)
        extra_context = {
            **(extra_context or {}),
            "nova_list_workbench": True,
            "show_product_board": can_view_board(request, self),
            "show_product_workspace": self.has_view_or_change_permission(request),
            "show_product_recycle_bin": can_view_recycle_bin(request, self),
        }
        if apps.is_installed("stock_import"):
            from stock_import.views import can_import
            extra_context["show_stock_import"] = can_import(request, self)
        action = product_csv_action(request.GET)
        if action and can_export_products(request, self):
            extra_context.update(product_csv_action=action, product_csv_limit=MAX_EXPORT_ROWS)
        if ProductActivityDayFilter.parameter_name in request.GET and self.has_view_or_change_permission(request):
            # Django constructs the page formset after creating the changelist.
            with timezone.override(ProductActivityDayFilter.signed_window(request).zone):
                return super().changelist_view(request, extra_context)
        return super().changelist_view(request, extra_context)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        # Demo-only opt-in. The theme never changes a host ModelAdmin's fields.
        # This stays a CheckboxInput and submits through Django's own formset.
        if db_field.name == "featured":
            kwargs["widget"] = forms.CheckboxInput(attrs={
                "class": "nova-switch",
                "aria-label": "精选推荐（保存后生效）",
                "title": "精选推荐：修改后请点击保存",
            })
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    @admin.display(description="状态", ordering="status")
    def status_badge(self, obj):
        # Keep text and native sorting; no clickable or fabricated switch state.
        tone = obj.status if obj.status in Product.Status.values else "unknown"
        return format_html('<span class="nova-status nova-status--{}">{}</span>', tone, obj.get_status_display())

    @admin.action(description="提交所选草稿上架审批", permissions=["change"])
    def publish_products(self, request, queryset):
        return publication_task_action(request, self, queryset)


@admin.register(MemberProfile)
class MemberProfileAdmin(ColumnPreferencesMixin, BoundedPaginationAdminMixin, DemoMediaAdminMixin, admin.ModelAdmin):
    nova_preference_columns = ("image_thumbnail", "member_code", "tier", "active", "joined_at")
    media_kind = "avatar"
    media_field = "avatar_key"
    media_column_label = "头像"
    list_display = ["name", "image_thumbnail", "member_code", "tier", "active", "joined_at"]
    search_fields = ["name", "member_code"]
    search_help_text = "搜索会员姓名或会员编号"
    list_filter = ["tier", "active"]
    list_per_page = 20


@admin.register(NewsItem)
class NewsItemAdmin(ColumnPreferencesMixin, BoundedPaginationAdminMixin, DemoMediaAdminMixin, admin.ModelAdmin):
    nova_preference_columns = ("image_thumbnail", "section", "status", "published_on")
    media_kind = "cover"
    media_field = "cover_key"
    media_label_field = "title"
    media_column_label = "封面"
    list_display = ["title", "image_thumbnail", "section", "status", "published_on"]
    search_fields = ["title"]
    search_help_text = "搜索新闻标题"
    list_filter = ["section", "status"]
    list_per_page = 20


# Register the separate native admin form variants after the shared models.
from . import collection_admin  # noqa: E402, F401
