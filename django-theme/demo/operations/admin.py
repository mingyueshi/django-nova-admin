from collections import Counter
from decimal import Decimal
from itertools import groupby

from django import forms
from django.contrib import admin, messages
from django.contrib.admin import helpers
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q, Sum
from django.http import HttpResponse, HttpResponseNotAllowed, HttpResponseRedirect
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils import timezone

from catalog.models import Product
from catalog.navigation import positive_id
from .common import StaleEdit
from .finance_admin import ReceiptConfirmationMixin, SaleRefundMixin
from .models import (Application, ApplicationEvent, BalanceEntry, Batch, DemoSite, Feed, Holding, MemberAccount,
                     OrderCase, OrderEntry, PaymentChannel, PaymentReceipt, Quote, Review, ReviewDecision,
                     SaleDelivery, SaleOrder, SiteProduct, SourceOffer, TopUp, Voucher, VoucherBatch, VoucherRedemption)
from .models import AgentMovement, Commission, PayoutReceipt, Promoter, Referral, Withdrawal
from .models import BusinessReport, PaymentReceiptEvent, ReportLine, SaleRefund, SiteGroup
from .reports import EVENTS, METRICS, event_window, refresh_report, report_bounds
from .payments import BalanceLimit, reconcile_receipt
from .promotions import PromotionError, record_payout, review_withdrawal, settle_commission, submit_withdrawal
from .sales import SaleBlocked, cancel_order, deliver_order, pay_order
from .vouchers import RedemptionError, issue_batch, redeem_voucher


class RecordAdmin(admin.ModelAdmin):
    list_per_page = 30
    workflows = ()

    @admin.display(description="业务操作")
    def workflow(self, obj):
        if not obj or not obj.pk:
            return "保存记录后可操作"
        return format_html_join(" · ", '<a href="{}">{}</a>', (
            (reverse("operations:" + route, args=[obj.pk]), label) for route, label in self.workflows
        ))

    def render_entry_form(self, request, form, title, form_url, extra_context):
        fields = [(None, {"fields": tuple(form.fields)})]
        adminform = helpers.AdminForm(form, fields, {}, model_admin=self)
        return self.render_change_form(request, {
            **self.admin_site.each_context(request), **(extra_context or {}), "title": title,
            "adminform": adminform, "inline_admin_formsets": [], "errors": helpers.AdminErrorList(form, []),
            "media": self.media + adminform.media, "show_save_and_continue": False, "show_save_and_add_another": False,
        }, add=True, form_url=form_url)


class RevisionForm(forms.ModelForm):
    loaded_revision = forms.IntegerField(widget=forms.HiddenInput(), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["loaded_revision"] = self.instance.revision


class VersionedAdmin(RecordAdmin):
    form = RevisionForm

    def save_model(self, request, obj, form, change):
        if not change:
            return super().save_model(request, obj, form, change)
        changes = {field.attname: getattr(obj, field.attname) for field in obj._meta.concrete_fields
                   if field.name in form.changed_data}
        updated = self.model.objects.filter(pk=obj.pk, revision=form.cleaned_data["loaded_revision"]).update(
            revision=F("revision") + 1, **changes)
        if not updated:
            raise StaleEdit
        obj.refresh_from_db()

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except StaleEdit:
            return HttpResponse("这条记录已更新，请刷新后重新核对。", status=409)


class HistoryAdmin(RecordAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ListingInline(admin.TabularInline):
    model = SiteProduct
    extra = 0
    raw_id_fields = ("product",)


@admin.register(DemoSite)
class SiteAdmin(VersionedAdmin):
    list_display = ("name", "domain", "group", "usd_rate", "markup", "maintenance", "workflow")
    list_filter = ("group", "theme", "maintenance")
    list_select_related = ("group",)
    search_fields = ("name", "domain")
    readonly_fields = ("workflow",)
    inlines = (ListingInline,)
    workflows = (("setting", "测算价格"), ("site", "预览店铺"))


@admin.register(SiteProduct)
class SiteProductAdmin(RecordAdmin):
    list_display = ("product", "site", "position")
    list_filter = ("site",)
    list_select_related = ("product", "site")
    raw_id_fields = ("product",)
    search_fields = ("product__sku", "product__name", "site__name")


@admin.register(Feed)
class FeedAdmin(VersionedAdmin):
    list_display = ("name", "currency", "interval", "active", "cursor", "workflow")
    list_filter = ("currency", "active")
    search_fields = ("name", "metric")
    readonly_fields = ("active", "tested", "cursor", "workflow")
    workflows = (("plan", "管理计划"),)

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.batches.exists():
            return (*self.readonly_fields, "currency", "metric")
        return self.readonly_fields


@admin.register(SourceOffer)
class SourceOfferAdmin(RecordAdmin):
    list_display = ("product", "feed", "amount", "sampled_at", "note")
    list_select_related = ("product", "feed")
    list_filter = ("feed",)
    search_fields = ("product__name", "product__sku", "feed__name")
    raw_id_fields = ("product",)


@admin.register(Batch)
class BatchAdmin(HistoryAdmin):
    list_display = ("id", "feed", "kind", "cursor", "created_at", "workflow")
    list_select_related = ("feed",)
    list_filter = ("feed", "kind")
    search_fields = ("feed__name",)
    workflows = (("batch", "查看批次报价"),)


@admin.register(Quote)
class QuoteAdmin(HistoryAdmin):
    list_display = ("product", "batch", "amount", "sampled_at", "note")
    list_select_related = ("product", "batch__feed")
    list_filter = ("batch__feed", "batch__kind")
    search_fields = ("product__name", "product__sku", "batch__feed__name")


class OrderEntryInline(admin.TabularInline):
    model = OrderEntry
    extra = 0


@admin.register(OrderCase)
class OrderAdmin(RecordAdmin):
    list_display = ("number", "customer", "product", "amount", "issue", "closed", "workflow")
    list_select_related = ("customer", "product")
    list_filter = ("issue", "closed")
    search_fields = ("number", "sale__number", "customer__name", "product__sku", "entries__reference")
    raw_id_fields = ("product", "customer")
    inlines = (OrderEntryInline,)
    workflows = (("case", "核对流水"),)

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.sale_id:
            return ("sale", "number", "customer", "product", "amount", "issue", "closed")
        return ()

    def has_delete_permission(self, request, obj=None):
        return not (obj and obj.sale_id) and super().has_delete_permission(request, obj)


@admin.register(OrderEntry)
class OrderEntryAdmin(RecordAdmin):
    list_display = ("order", "kind", "reference", "detail", "recorded_at")
    list_select_related = ("order",)
    list_filter = ("kind",)
    search_fields = ("order__number", "reference", "detail")
    raw_id_fields = ("order",)


@admin.register(MemberAccount)
class AccountAdmin(VersionedAdmin):
    list_display = ("customer", "balance")
    list_select_related = ("customer",)
    search_fields = ("customer__member_code", "customer__name")
    raw_id_fields = ("customer",)

    def get_readonly_fields(self, request, obj=None):
        return ("customer",) if obj else ()

    def save_model(self, request, obj, form, change):
        before = form.initial["balance"] if change else Decimal("0.00")
        super().save_model(request, obj, form, change)
        if obj.balance != before:
            BalanceEntry.objects.create(account=obj, before=before, after=obj.balance, operator=request.user.get_username(),
                                        reason="后台调整余额" if change else "开户余额")


@admin.register(Holding)
class HoldingAdmin(RecordAdmin):
    list_display = ("customer", "product", "quantity")
    list_select_related = ("customer", "product")
    search_fields = ("customer__member_code", "customer__name", "product__sku")
    raw_id_fields = ("customer", "product")


@admin.register(Application)
class ApplicationAdmin(VersionedAdmin):
    list_display = ("name", "scope", "key_prefix", "workflow")
    search_fields = ("name", "scope")
    readonly_fields = ("key_prefix", "workflow")
    workflows = (("app", "管理凭据"),)


@admin.register(ApplicationEvent)
class ApplicationEventAdmin(HistoryAdmin):
    list_display = ("application", "operator", "recorded_at", "result")
    list_select_related = ("application",)
    list_filter = ("application",)
    search_fields = ("application__name", "operator", "result")


class ReviewForm(RevisionForm):
    def clean(self):
        data = super().clean()
        order = data.get("order")
        if order and order.customer_id != getattr(data.get("customer"), "pk", None):
            self.add_error("order", "请选择该会员的订单。")
        return data


@admin.register(Review)
class ReviewAdmin(VersionedAdmin):
    form = ReviewForm
    list_display = ("number", "customer", "order", "status", "workflow")
    list_select_related = ("customer", "order")
    list_filter = ("status",)
    search_fields = ("number", "customer__name", "order__number")
    raw_id_fields = ("order", "customer")
    readonly_fields = ("status", "workflow")
    workflows = (("review", "审核申请"),)

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.status == "reviewed":
            return (*self.readonly_fields, "number", "customer", "order")
        return self.readonly_fields


@admin.register(ReviewDecision)
class DecisionAdmin(HistoryAdmin):
    list_display = ("review", "operator", "result", "recorded_at")
    list_select_related = ("review",)
    search_fields = ("review__number", "operator", "note")


@admin.register(PaymentChannel)
class PaymentChannelAdmin(RecordAdmin):
    list_display = ("name", "code", "enabled")
    search_fields = ("name", "code")
    list_filter = ("enabled",)

    def get_list_display(self, request):
        if request.user.has_perm("operations.view_topup") or request.user.has_perm("operations.change_topup"):
            return (*self.list_display, "credited_today")
        return self.list_display

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            day_total=Sum("topups__amount", filter=Q(topups__credited_at__date=timezone.localdate())))

    @admin.display(description="今日已入账（元）", ordering="day_total")
    def credited_today(self, obj):
        return format(obj.day_total or 0, ".2f")


class FinancialRecordAdmin(RecordAdmin):
    """Recorded payment evidence may be added and read. Reconciliation owns later updates."""

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ReceiptInline(admin.TabularInline):
    model = PaymentReceipt
    fields = ("reference", "channel", "amount", "confirmed", "result", "processed_at")
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


class ReceiptEventInline(admin.TabularInline):
    model = PaymentReceiptEvent
    fields = ("recorded_at", "evidence_reference", "channel", "amount", "note", "result", "operator")
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(TopUp)
class TopUpAdmin(FinancialRecordAdmin):
    list_display = ("number", "site", "account", "channel", "amount", "created_at", "credited_at")
    list_select_related = ("account__customer", "channel", "site")
    search_fields = ("number", "account__customer__name", "account__customer__member_code")
    list_filter = ("site", "site_group", "channel", ("credited_at", admin.EmptyFieldListFilter))
    raw_id_fields = ("account",)
    readonly_fields = ("created_at", "credited_at", "site_group")
    inlines = (ReceiptInline,)

    def get_inlines(self, request, obj=None):
        return self.inlines if obj else ()

    @admin.display(description="回执")
    def register_receipt(self, obj):
        url = reverse("admin:operations_paymentreceipt_add", query={"order": obj.pk, "channel": obj.channel_id})
        return format_html('<a href="{}">登记回执</a>', url)

    def get_list_display(self, request):
        if request.user.has_perm("operations.add_paymentreceipt"):
            return (*self.list_display, "register_receipt")
        return self.list_display

    def get_readonly_fields(self, request, obj=None):
        if obj and request.user.has_perm("operations.add_paymentreceipt"):
            return (*self.readonly_fields, "register_receipt")
        return self.readonly_fields

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "channel":
            kwargs["queryset"] = PaymentChannel.objects.filter(enabled=True)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(PaymentReceipt)
class PaymentReceiptAdmin(ReceiptConfirmationMixin, FinancialRecordAdmin):
    list_display = ("reference", "order", "channel", "amount", "confirmed", "result", "operator")
    list_select_related = ("channel", "order")
    list_filter = ("result", "channel", "confirmed")
    search_fields = ("reference", "order__number", "order__account__customer__member_code")
    raw_id_fields = ("order",)
    readonly_fields = ("received_at", "result", "processed_at", "operator")
    actions = ("reconcile",)
    inlines = (ReceiptEventInline,)

    def get_inlines(self, request, obj=None):
        return self.inlines if obj else ()

    def has_reconcile_permission(self, request):
        return request.user.has_perm("operations.reconcile_paymentreceipt")

    @admin.action(description="核对所选回执并入账", permissions=["reconcile"])
    def reconcile(self, request, queryset):
        counts = Counter()
        limits = 0
        # Materialize first: do not keep a read cursor open while writing.
        for pk in list(queryset.order_by("pk").values_list("pk", flat=True)):
            try:
                outcome = reconcile_receipt(pk, request.user.get_username())
            except BalanceLimit:
                limits += 1
            else:
                counts[outcome.label if outcome else "已核对，跳过"] += 1
        if counts:
            self.message_user(request, "；".join(f"{label} {count} 笔" for label, count in counts.items()))
        if limits:
            self.message_user(request, f"{limits} 笔将超出账户余额上限，仍待核对。", level=messages.WARNING)


@admin.register(PaymentReceiptEvent)
class PaymentReceiptEventAdmin(HistoryAdmin):
    list_display = ("receipt", "evidence_reference", "channel", "amount", "result", "operator", "recorded_at")
    list_select_related = ("receipt", "channel")
    list_filter = ("result", "channel")
    search_fields = ("receipt__reference", "receipt__order__number", "evidence_reference", "note", "operator")


@admin.register(BalanceEntry)
class BalanceEntryAdmin(HistoryAdmin):
    list_display = ("recorded_at", "account", "reason", "difference", "before", "after", "receipt", "sale", "refund", "operator")
    list_select_related = ("account__customer", "receipt", "sale", "refund__order")
    list_filter = ("reason", "recorded_at")
    search_fields = ("account__customer__name", "account__customer__member_code",
                     "receipt__reference", "receipt__order__number", "sale__number", "refund__order__number",
                     "redemption__voucher__batch__number", "redemption__voucher__code", "operator")

    @admin.display(description="变动金额（元）")
    def difference(self, obj):
        return format(obj.after - obj.before, "+.2f")


class SaleEvidenceInline(admin.TabularInline):
    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class SalePaymentInline(SaleEvidenceInline):
    model = BalanceEntry
    fields = ("recorded_at", "before", "after", "operator")


class SaleDeliveryInline(SaleEvidenceInline):
    model = SaleDelivery
    fields = ("recorded_at", "stock_before", "stock_after", "held_before", "held_after", "operator")


class SaleCaseInline(SaleEvidenceInline):
    model = OrderCase
    fields = ("number", "issue", "closed")


class SaleRefundInline(SaleEvidenceInline):
    model = SaleRefund
    fields = ("recorded_at", "kind", "amount", "quantity", "reason", "operator")


class SaleProductChoice(forms.ModelChoiceField):
    def label_from_instance(self, product):
        return f"{product.name} · {product.sku} · ¥{product.price} · 可售 {product.stock} 件"


@admin.register(SaleOrder)
class SaleOrderAdmin(SaleRefundMixin, FinancialRecordAdmin):
    list_display = ("number", "site", "account", "product_name", "quantity", "unit_price", "total", "state", "created_at")
    list_select_related = ("account__customer", "site")
    list_filter = ("site", "site_group", "state")
    search_fields = ("number", "sku", "product_name", "account__customer__name", "account__customer__member_code")
    actions = ("pay", "dispatch", "cancel")
    inlines = (SalePaymentInline, SaleDeliveryInline, SaleCaseInline, SaleRefundInline)

    def lookup_allowed(self, lookup, value, request):
        if lookup in {"debit__recorded_at__gte", "debit__recorded_at__lt",
                      "delivery__recorded_at__gte", "delivery__recorded_at__lt",
                      "refund__recorded_at__gte", "refund__recorded_at__lt", "refund__kind"}:
            return True
        return super().lookup_allowed(lookup, value, request)

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return (*super().get_readonly_fields(request, obj), "site_group", "product_name", "sku", "unit_price",
                    "total", "state", "created_at", "cancelled_at", "cancelled_by")
        return super().get_readonly_fields(request, obj)

    def get_inlines(self, request, obj=None):
        return self.inlines if obj else ()

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "product":
            kwargs["form_class"] = SaleProductChoice
            kwargs["queryset"] = Product.objects.filter(status=Product.Status.ACTIVE, price__gt=0, stock__gt=0)
        if db_field.name == "account":
            kwargs["queryset"] = MemberAccount.objects.filter(customer__active=True).select_related("customer")
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def has_pay_permission(self, request):
        return request.user.has_perm("operations.pay_saleorder")

    def has_dispatch_permission(self, request):
        return request.user.has_perm("operations.deliver_saleorder")

    def has_cancel_permission(self, request):
        return request.user.has_perm("operations.cancel_saleorder")

    def process_orders(self, request, queryset, operation):
        counts = Counter()
        for pk in list(queryset.order_by("pk").values_list("pk", flat=True)):
            try:
                message = operation(pk, request.user.get_username())
            except SaleBlocked as problem:
                message = str(problem)
            counts[message] += 1
        self.message_user(request, "，".join(f"{message} {count} 笔" for message, count in counts.items()))

    @admin.action(description="用会员余额付款", permissions=["pay"])
    def pay(self, request, queryset):
        self.process_orders(request, queryset, pay_order)

    @admin.action(description="发货到会员库存", permissions=["dispatch"])
    def dispatch(self, request, queryset):
        self.process_orders(request, queryset, deliver_order)

    @admin.action(description="取消未付款订单", permissions=["cancel"])
    def cancel(self, request, queryset):
        self.process_orders(request, queryset, cancel_order)


@admin.register(SaleDelivery)
class SaleDeliveryAdmin(HistoryAdmin):
    list_display = ("order", "stock_before", "stock_after", "held_before", "held_after", "operator", "recorded_at")
    list_select_related = ("order",)
    search_fields = ("order__number", "order__sku", "order__account__customer__member_code", "operator")


class RefundBalanceInline(SaleEvidenceInline):
    model = BalanceEntry
    fields = ("recorded_at", "before", "after", "reason", "operator")


@admin.register(SaleRefund)
class SaleRefundAdmin(HistoryAdmin):
    list_display = ("order", "kind", "amount", "quantity", "reason", "operator", "recorded_at")
    list_select_related = ("order",)
    list_filter = ("kind", "recorded_at")
    search_fields = ("order__number", "order__sku", "order__account__customer__member_code", "reason", "operator")
    inlines = (RefundBalanceInline,)


@admin.register(VoucherBatch)
class VoucherBatchAdmin(VersionedAdmin):
    list_display = ("number", "amount", "quantity", "usage", "issued_at", "issued_by")
    list_filter = (("issued_at", admin.EmptyFieldListFilter),)
    search_fields = ("number", "issued_by")
    readonly_fields = ("issued_at", "issued_by")
    actions = ("issue",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(used_count=Count("vouchers", filter=Q(vouchers__redeemed_at__isnull=False)))

    def get_list_display(self, request):
        if self.admin_site.get_model_admin(Voucher).has_view_permission(request):
            return (*self.list_display, "voucher_list")
        return self.list_display

    @admin.display(description="兑换码")
    def voucher_list(self, obj):
        if not obj.issued_at:
            return "—"
        url = reverse("admin:operations_voucher_changelist", query={"batch__id__exact": obj.pk})
        return format_html('<a href="{}">查看本批兑换码</a>', url)

    @admin.display(description="已兑换 / 已发码")
    def usage(self, obj):
        return f"{obj.used_count} / {obj.quantity}" if obj.issued_at else "待发码"

    def has_change_permission(self, request, obj=None):
        return not (obj and obj.issued_at) and super().has_change_permission(request, obj)

    def has_issue_permission(self, request):
        return request.user.has_perm("operations.issue_voucherbatch")

    @admin.action(description="生成所选批次的兑换码", permissions=["issue"])
    def issue(self, request, queryset):
        generated = skipped = 0
        for pk in list(queryset.order_by("pk").values_list("pk", flat=True)):
            count = issue_batch(pk, request.user.get_username())
            generated += count
            if not count:
                skipped += 1
        self.message_user(request, f"本次生成 {generated} 个兑换码，跳过已发码批次 {skipped} 个。")


@admin.register(Voucher)
class VoucherAdmin(HistoryAdmin):
    list_display = ("code", "batch", "sequence", "face_value", "redeemed_at")
    list_select_related = ("batch",)
    list_filter = ("batch", ("redeemed_at", admin.EmptyFieldListFilter))
    search_fields = ("code", "batch__number")

    @admin.display(description="面额（元）", ordering="batch__amount")
    def face_value(self, obj):
        return obj.batch.amount

    def get_list_display(self, request):
        if request.user.has_perm("operations.add_voucherredemption"):
            return (*self.list_display, "redeem_link")
        return self.list_display

    @admin.display(description="操作")
    def redeem_link(self, obj):
        if obj.redeemed_at:
            return "已兑换"
        url = reverse("admin:operations_voucherredemption_add", query={"voucher_id": obj.pk})
        return format_html('<a href="{}">兑换到会员账户</a>', url)


class VoucherAccountChoice(forms.ModelChoiceField):
    def label_from_instance(self, account):
        return f"{account.customer.name} · {account.customer.member_code}"


class VoucherClaimForm(forms.ModelForm):
    code = forms.CharField(label="兑换码", max_length=32, widget=forms.TextInput(attrs={"autocomplete": "off"}))
    account = VoucherAccountChoice(label="到账会员账户", queryset=MemberAccount.objects.filter(
        customer__active=True).select_related("customer").order_by("customer__name", "pk"))

    class Meta:
        model = VoucherRedemption
        fields = ("code", "account")


@admin.register(VoucherRedemption)
class VoucherRedemptionAdmin(HistoryAdmin):
    list_display = ("voucher", "account", "amount", "recorded_at", "operator")
    list_select_related = ("voucher__batch", "account__customer")
    list_filter = ("voucher__batch", "recorded_at")
    search_fields = ("voucher__code", "voucher__batch__number", "account__customer__name",
                     "account__customer__member_code", "operator")

    def has_add_permission(self, request):
        return request.user.has_perm("operations.add_voucherredemption")

    def get_readonly_fields(self, request, obj=None):
        if obj and self.admin_site.get_model_admin(BalanceEntry).has_view_permission(request):
            return ("ledger_link",)
        return ()

    @admin.display(description="入账流水")
    def ledger_link(self, obj):
        entry = obj.credit
        url = reverse("admin:operations_balanceentry_change", args=[entry.pk])
        return format_html('<a href="{}">{} → {} 元</a>', url, entry.before, entry.after)

    def add_view(self, request, form_url="", extra_context=None):
        if not self.has_add_permission(request):
            raise PermissionDenied
        if request.method not in ("GET", "HEAD", "POST"):
            return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
        initial = {}
        pk = positive_id(request.GET.get("voucher_id", ""))
        if request.method == "GET" and pk and self.admin_site.get_model_admin(Voucher).has_view_permission(request):
            initial["code"] = Voucher.objects.filter(pk=pk).values_list("code", flat=True).first()
        form = VoucherClaimForm(request.POST if request.method == "POST" else None, initial=initial)
        if request.method == "POST" and form.is_valid():
            try:
                # Validate the form before starting the write transaction, including on SQLite.
                with transaction.atomic():
                    record = redeem_voucher(form.cleaned_data["code"], form.cleaned_data["account"].pk,
                                            request.user.get_username())
                    self.log_addition(request, record, [{"added": {}}])
            except RedemptionError as exc:
                form.add_error(exc.field, str(exc))
            else:
                self.message_user(request, f"{record.account} 已到账 {record.amount:.2f} 元。", messages.SUCCESS)
                url = (reverse("admin:operations_voucherredemption_change", args=[record.pk])
                       if self.has_view_permission(request, record) else reverse("admin:operations_voucherredemption_add"))
                return HttpResponseRedirect(url)
        return self.render_entry_form(request, form, "兑换到会员账户", form_url, extra_context)


@admin.register(Promoter)
class PromoterAdmin(VersionedAdmin):
    list_display = ("code", "member", "rate", "available", "frozen")
    search_fields = ("code", "member__name", "member__member_code")
    list_select_related = ("member",)
    readonly_fields = ("available", "frozen")
    raw_id_fields = ("member",)

    def get_readonly_fields(self, request, obj=None):
        return (*self.readonly_fields, "member") if obj else self.readonly_fields


@admin.register(Referral)
class ReferralAdmin(FinancialRecordAdmin):
    list_display = ("invitee", "promoter", "bound_at")
    search_fields = ("invitee__name", "invitee__member_code", "promoter__code", "promoter__member__name")
    list_select_related = ("invitee", "promoter__member")
    raw_id_fields = ("invitee", "promoter")
    readonly_fields = ("bound_at",)


def process_promotion_records(model_admin, request, queryset, operation, **options):
    counts = Counter()
    for pk in list(queryset.order_by("pk").values_list("pk", flat=True)):
        try:
            operation(pk, request.user.get_username(), **options)
        except PromotionError as exc:
            counts[str(exc)] += 1
        else:
            counts["已办理"] += 1
    model_admin.message_user(request, "　".join(f"{label} {count} 笔" for label, count in counts.items()),
                             messages.SUCCESS if len(counts) == 1 and "已办理" in counts else messages.WARNING)


@admin.register(Commission)
class CommissionAdmin(HistoryAdmin):
    list_display = ("order", "referral", "base", "rate", "amount", "earned_at", "settled_at", "settled_by")
    list_select_related = ("order", "referral__promoter__member", "referral__invitee")
    list_filter = (("settled_at", admin.EmptyFieldListFilter),)
    search_fields = ("order__number", "referral__promoter__code", "referral__invitee__name", "settled_by")
    actions = ("settle",)

    def has_settle_permission(self, request):
        return request.user.has_perm("operations.settle_commission")

    @admin.action(description="结算到代理余额", permissions=["settle"])
    def settle(self, request, queryset):
        process_promotion_records(self, request, queryset, settle_commission)


@admin.register(Withdrawal)
class WithdrawalAdmin(FinancialRecordAdmin):
    list_display = ("number", "promoter", "amount", "status", "submitted_by", "reviewed_by")
    list_select_related = ("promoter__member",)
    list_filter = ("status",)
    search_fields = ("number", "promoter__code", "promoter__member__name", "reviewed_by")
    raw_id_fields = ("promoter",)
    readonly_fields = ("status", "submitted_at", "submitted_by", "reviewed_at", "reviewed_by")
    actions = ("submit", "approve", "reject")

    def get_list_display(self, request):
        if request.user.has_perm("operations.add_payoutreceipt"):
            return (*self.list_display, "payout_link")
        return self.list_display

    @admin.display(description="打款登记")
    def payout_link(self, obj):
        if obj.status != Withdrawal.Status.APPROVED:
            return "—"
        url = reverse("admin:operations_payoutreceipt_add", query={"withdrawal": obj.pk})
        return format_html('<a href="{}">登记凭证</a>', url)

    def has_submit_permission(self, request):
        return request.user.has_perm("operations.submit_withdrawal")

    def has_review_permission(self, request):
        return request.user.has_perm("operations.review_withdrawal")

    @admin.action(description="提交提现并冻结金额", permissions=["submit"])
    def submit(self, request, queryset):
        process_promotion_records(self, request, queryset, submit_withdrawal)

    @admin.action(description="审核通过，转为待打款", permissions=["review"])
    def approve(self, request, queryset):
        process_promotion_records(self, request, queryset, review_withdrawal, approve=True)

    @admin.action(description="驳回并退回可用余额", permissions=["review"])
    def reject(self, request, queryset):
        process_promotion_records(self, request, queryset, review_withdrawal, approve=False)


class WithdrawalChoice(forms.ModelChoiceField):
    def label_from_instance(self, item):
        return f"{item.number} · {item.promoter} · {item.amount:.2f} 元"


class PayoutForm(forms.ModelForm):
    withdrawal = WithdrawalChoice(label="待打款提现单", queryset=Withdrawal.objects.filter(
        status=Withdrawal.Status.APPROVED).select_related("promoter__member"))

    class Meta:
        model = PayoutReceipt
        fields = ("withdrawal", "reference")
        help_texts = {"reference": "填写线下打款凭证号。演示中可填写自拟编号，登记后扣减冻结余额。"}


@admin.register(PayoutReceipt)
class PayoutReceiptAdmin(HistoryAdmin):
    list_display = ("reference", "withdrawal", "operator", "recorded_at")
    list_select_related = ("withdrawal",)
    search_fields = ("reference", "withdrawal__number", "operator")
    readonly_fields = ("operator", "recorded_at")

    def has_add_permission(self, request):
        return request.user.has_perm("operations.add_payoutreceipt")

    def add_view(self, request, form_url="", extra_context=None):
        if not self.has_add_permission(request):
            raise PermissionDenied
        if request.method not in ("GET", "HEAD", "POST"):
            return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
        form = PayoutForm(request.POST if request.method == "POST" else None,
                          initial={"withdrawal": positive_id(request.GET.get("withdrawal", ""))})
        if request.method == "POST" and form.is_valid():
            try:
                with transaction.atomic():
                    receipt = record_payout(form.cleaned_data["withdrawal"].pk, form.cleaned_data["reference"],
                                            request.user.get_username())
                    self.log_addition(request, receipt, [{"added": {}}])
            except PromotionError as exc:
                form.add_error(None, str(exc))
            else:
                self.message_user(request, f"已登记 {receipt.withdrawal} 的打款凭证 {receipt.reference}。", messages.SUCCESS)
                url = (reverse("admin:operations_payoutreceipt_change", args=[receipt.pk])
                       if self.has_view_permission(request, receipt) else reverse("admin:operations_payoutreceipt_add"))
                return HttpResponseRedirect(url)
        return self.render_entry_form(request, form, "登记代理打款凭证", form_url, extra_context)


@admin.register(AgentMovement)
class AgentMovementAdmin(HistoryAdmin):
    list_display = ("promoter", "kind", "commission", "withdrawal", "available_before", "available_after",
                    "frozen_before", "frozen_after", "operator", "recorded_at")
    list_select_related = ("promoter__member", "commission__order", "withdrawal")
    list_filter = ("kind",)
    search_fields = ("promoter__code", "promoter__member__name", "commission__order__number", "withdrawal__number", "operator")


@admin.register(SiteGroup)
class SiteGroupAdmin(RecordAdmin):
    list_display = ("name", "site_count")
    search_fields = ("name",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(num_sites=Count("sites"))

    def get_list_display(self, request):
        fields = list(self.list_display)
        if self.admin_site.get_model_admin(DemoSite).has_view_permission(request):
            fields.append("members_link")
        if self.admin_site.get_model_admin(ReportLine).has_view_permission(request):
            fields.append("reports_link")
        return fields

    @admin.display(description="分组成员")
    def members_link(self, obj):
        url = reverse("admin:operations_demosite_changelist", query={"group__id__exact": obj.pk})
        return format_html('<a href="{}">查看当前站点</a>', url)

    @admin.display(description="经营记录")
    def reports_link(self, obj):
        url = reverse("admin:operations_reportline_changelist", query={"site_group__id__exact": obj.pk})
        return format_html('<a href="{}">查看分站明细</a>', url)

    @admin.display(description="当前站点数", ordering="num_sites")
    def site_count(self, obj):
        return obj.num_sites


class ReportForm(forms.ModelForm):
    class Meta:
        model = BusinessReport
        fields = ("period", "start")
        labels = {"start": "报表日期"}
        widgets = {"start": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})}
        help_texts = {"start": "日报选当天，月报选该月任意一天。"}

    def clean_start(self):
        day = self.cleaned_data["start"]
        if day > timezone.localdate(timezone=timezone.get_default_timezone()):
            raise forms.ValidationError("请选择今天或更早的日期。")
        return day.replace(day=1) if self.cleaned_data.get("period") == BusinessReport.Period.MONTH else day


def report_values(record):
    return [f"{record[metric]:.2f}" if metric.endswith("_amount") else record[metric] for metric in METRICS]


@admin.register(BusinessReport)
class BusinessReportAdmin(FinancialRecordAdmin):
    list_display = ("__str__", "topup_total", "sales_total", "refund_total", "net_sales_total", "generated_at", "generated_by")
    list_filter = ("period",)
    readonly_fields = ("generated_at", "generated_by")
    actions = ("refresh",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            credited=Sum("lines__topup_amount", default=0), paid=Sum("lines__paid_amount", default=0),
            refunded=Sum("lines__refund_amount", default=0), net=Sum("lines__net_sales_amount", default=0))

    @admin.display(description="充值入账（元）", ordering="credited")
    def topup_total(self, obj):
        return f"{obj.credited:.2f}"

    @admin.display(description="商城实付（元）", ordering="paid")
    def sales_total(self, obj):
        return f"{obj.paid:.2f}"

    @admin.display(description="商城退款（元）", ordering="refunded")
    def refund_total(self, obj):
        return f"{obj.refunded:.2f}"

    @admin.display(description="商城净收（元）", ordering="net")
    def net_sales_total(self, obj):
        return f"{obj.net:.2f}"

    def has_refresh_permission(self, request):
        return request.user.has_perm("operations.refresh_businessreport")

    @admin.action(description="按最新流水重算所选报表", permissions=["refresh"])
    def refresh(self, request, queryset):
        ids = list(queryset.values_list("pk", flat=True))
        for pk in ids:
            refresh_report(pk, request.user.get_username())
        self.message_user(request, f"已重算 {len(ids)} 份报表。", messages.SUCCESS)

    def add_view(self, request, form_url="", extra_context=None):
        if not self.has_add_permission(request):
            raise PermissionDenied
        if request.method not in ("GET", "HEAD", "POST"):
            return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
        form = ReportForm(request.POST if request.method == "POST" else None, initial={
            "start": timezone.localdate(timezone=timezone.get_default_timezone()), "period": BusinessReport.Period.DAY})
        if request.method == "POST" and form.is_valid():
            report = form.save(commit=False)
            try:
                with transaction.atomic():
                    report.save(force_insert=True)
                    refresh_report(report.pk, request.user.get_username())
                    self.log_addition(request, report, [{"added": {}}])
            except IntegrityError:
                if not BusinessReport.objects.filter(period=report.period, start=report.start).exists():
                    raise
                form.add_error(None, "该期间已有报表，可在列表选择后重算。")
            else:
                self.message_user(request, f"已生成 {report}。", messages.SUCCESS)
                url = (reverse("admin:operations_businessreport_change", args=[report.pk])
                       if self.has_view_permission(request, report) else reverse("admin:operations_businessreport_add"))
                return HttpResponseRedirect(url)
        return self.render_entry_form(request, form, "生成经营报表", form_url, extra_context)

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        if obj:
            bounds = report_bounds(obj)
            events = [event for event in EVENTS if self.admin_site.get_model_admin(event.model).has_view_permission(request)]
            lines = obj.lines.select_related("site", "site_group").order_by("site_group__name", "site__name", "pk")
            groups, overall = [], Counter()
            for group, items in groupby(lines, key=lambda line: line.site_group):
                rows, subtotal = [], Counter()
                for line in items:
                    values = {metric: getattr(line, metric) for metric in METRICS}
                    scope = {"site__id__exact": line.site_id} if line.site_id else {"site__isnull": "True"}
                    if line.site_group_id:
                        scope["site_group__id__exact"] = line.site_group_id
                    else:
                        scope["site_group__isnull"] = "True"
                    links = []
                    for event in events:
                        if values[event.count]:
                            date_filters = {key: value.isoformat() if hasattr(value, "isoformat") else value
                                            for key, value in event_window(event, bounds).items()}
                            url = reverse(f"admin:operations_{event.model._meta.model_name}_changelist",
                                          query={**scope, **date_filters})
                            links.append({"label": event.label, "url": url})
                    subtotal.update(values)
                    rows.append({"label": line.site or "未记录站点", "values": report_values(values), "links": links})
                overall.update(subtotal)
                label = str(group or "未记录分组")
                groups.append({"label": label, "rows": rows,
                               "subtotal": {"label": f"{label}小计", "values": report_values(subtotal)}})
            context.update(report_groups=groups, report_total={"label": "全部站点合计", "values": report_values(overall)},
                           report_links_heading="核对原单" if events else "",
                           metric_labels=[ReportLine._meta.get_field(metric).verbose_name for metric in METRICS])
        return super().render_change_form(request, context, add, change, form_url, obj)


@admin.register(ReportLine)
class ReportLineAdmin(HistoryAdmin):
    list_display = ("report", "site_group", "site", *METRICS)
    list_select_related = ("report", "site", "site_group")
    list_filter = ("report", "site_group", "site")
