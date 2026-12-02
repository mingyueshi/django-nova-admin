"""Object-specific previews for append-only payment confirmations and full refunds."""
from decimal import Decimal

from django import forms
from django.contrib import admin, messages
from django.contrib.admin import helpers
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpResponseNotAllowed, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html

from .models import PaymentChannel, PaymentReceipt, SaleOrder
from .payments import BalanceLimit, ConfirmationError, confirm_receipt
from .sales import SaleBlocked, refund_order


TOKEN_SALT = "operations.financial-confirmation"


class ReceiptConfirmationForm(forms.Form):
    channel = forms.ModelChoiceField(label="确认渠道", queryset=PaymentChannel.objects.all())
    amount = forms.DecimalField(label="确认实收金额（元）", max_digits=10, decimal_places=2,
                                min_value=Decimal(".01"), max_value=Decimal("99999999.99"))
    evidence_reference = forms.CharField(label="补充凭据编号", max_length=80, strip=True)
    note = forms.CharField(label="确认或更正说明", max_length=200, strip=True,
                           widget=forms.Textarea(attrs={"rows": 3}))
    confirmed = forms.BooleanField(label="已核验渠道已收款，确认按上述实收金额办理入账")
    token = forms.CharField(widget=forms.HiddenInput)


class RefundForm(forms.Form):
    reason = forms.CharField(label="退款原因", max_length=200, strip=True, widget=forms.Textarea(attrs={"rows": 3}))
    confirmed = forms.BooleanField(label="已核对原订单、退款金额和商品去向，确认办理全额退款")
    token = forms.CharField(widget=forms.HiddenInput)


def validate_preview(form, expected):
    try:
        original = signing.loads(form.cleaned_data["token"], salt=TOKEN_SALT, max_age=1800)
    except signing.BadSignature:
        form.add_error(None, "确认页已过期或不完整，请返回原单重新打开。")
        return False
    if original != expected:
        form.add_error(None, "记录已更新，确认内容不再适用，请返回原单重新核对。")
        return False
    return True


def confirmation_page(owner, request, obj, form, *, title, evidence, explanation, submit_label, can_submit):
    request.current_app = owner.admin_site.name
    adminform = helpers.AdminForm(form, [(None, {"fields": tuple(form.fields)})], {}, model_admin=owner)
    return TemplateResponse(request, "admin/operations/financial_confirmation.html", {
        **owner.admin_site.each_context(request), "title": title, "opts": owner.model._meta,
        "original": obj, "adminform": adminform, "form": form, "media": owner.media + adminform.media,
        "errors": helpers.AdminErrorList(form, []), "evidence": evidence, "explanation": explanation,
        "submit_label": submit_label, "can_submit": can_submit,
        "original_url": reverse(f"{owner.admin_site.name}:operations_{owner.model._meta.model_name}_change", args=[obj.pk]),
    })


class ReceiptConfirmationMixin:
    def get_urls(self):
        return [path("<path:object_id>/confirm/", self.admin_site.admin_view(self.confirm_view),
                     name="operations_paymentreceipt_confirm"), *super().get_urls()]

    def has_confirm_permission(self, request):
        return request.user.has_perm("operations.confirm_paymentreceipt")

    @admin.display(description="渠道后续确认")
    def confirmation_link(self, obj):
        if obj.confirmed or obj.result not in (PaymentReceipt.Result.PENDING, PaymentReceipt.Result.UNCONFIRMED):
            return "—"
        url = reverse(f"{self.admin_site.name}:operations_paymentreceipt_confirm", args=[obj.pk])
        return format_html('<a href="{}">追加确认／更正凭据</a>', url)

    def get_list_display(self, request):
        fields = super().get_list_display(request)
        return (*fields, "confirmation_link") if self.has_confirm_permission(request) else fields

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        return (*fields, "confirmation_link") if obj and self.has_confirm_permission(request) else fields

    def confirm_view(self, request, object_id):
        if not self.has_confirm_permission(request):
            raise PermissionDenied
        if request.method not in ("GET", "HEAD", "POST"):
            return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
        receipt = self.get_object(request, object_id)
        if receipt is None:
            raise Http404
        if not self.has_view_permission(request, receipt):
            raise PermissionDenied
        preview = {"kind": "receipt", "user": request.user.pk, "pk": receipt.pk, "result": receipt.result,
                   "processed_at": receipt.processed_at.isoformat() if receipt.processed_at else None}
        form = ReceiptConfirmationForm(request.POST if request.method == "POST" else None, initial={
            "channel": receipt.channel_id, "amount": receipt.order.amount,
            "token": signing.dumps(preview, salt=TOKEN_SALT)})
        if request.method == "POST" and form.is_valid() and validate_preview(form, preview):
            try:
                with transaction.atomic():
                    event = confirm_receipt(receipt.pk, channel_id=form.cleaned_data["channel"].pk,
                                            amount=form.cleaned_data["amount"],
                                            evidence_reference=form.cleaned_data["evidence_reference"],
                                            note=form.cleaned_data["note"], operator=request.user.get_username())
                    self.log_change(request, receipt, f"追加确认凭据 {event.evidence_reference}：{event.get_result_display()}")
            except ConfirmationError as exc:
                form.add_error(exc.field, str(exc))
            except BalanceLimit:
                form.add_error(None, "入账后将超出账户余额上限，未追加确认，可处理余额后重试。")
            else:
                self.message_user(request, f"已追加确认凭据：{event.get_result_display()}。原始回执已保留。", messages.SUCCESS)
                return HttpResponseRedirect(reverse(f"{self.admin_site.name}:operations_paymentreceipt_change", args=[receipt.pk]))
        return confirmation_page(self, request, receipt, form, title="追加渠道确认凭据", evidence=(
            ("原回执", receipt.reference), ("充值订单", receipt.order.number), ("原渠道", receipt.channel),
            ("原实收金额", f"¥{receipt.amount:.2f}"), ("原收款确认", "已确认" if receipt.confirmed else "未确认"),
            ("应收金额", f"¥{receipt.order.amount:.2f}"), ("当前核对结果", receipt.get_result_display()),
        ), explanation="补充凭据会与原回执关联保存。实收金额必须等于订单应收金额，渠道必须与原回执和订单一致。",
            submit_label="确认追加并核对入账", can_submit=not receipt.confirmed and receipt.result in (
                PaymentReceipt.Result.PENDING, PaymentReceipt.Result.UNCONFIRMED))


class SaleRefundMixin:
    def get_urls(self):
        return [path("<path:object_id>/refund/", self.admin_site.admin_view(self.refund_view),
                     name="operations_saleorder_refund"), *super().get_urls()]

    def has_refund_permission(self, request):
        return request.user.has_perm("operations.refund_saleorder")

    @admin.display(description="售后处理")
    def refund_link(self, obj):
        if obj.state not in (SaleOrder.State.PAID, SaleOrder.State.DELIVERED):
            return "—"
        url = reverse(f"{self.admin_site.name}:operations_saleorder_refund", args=[obj.pk])
        label = "全额退货退款" if obj.state == SaleOrder.State.DELIVERED else "未发货全额退款"
        return format_html('<a href="{}">{}</a>', url, label)

    def get_list_display(self, request):
        fields = super().get_list_display(request)
        return (*fields, "refund_link") if self.has_refund_permission(request) else fields

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        return (*fields, "refund_link") if obj and self.has_refund_permission(request) else fields

    def refund_view(self, request, object_id):
        if not self.has_refund_permission(request):
            raise PermissionDenied
        if request.method not in ("GET", "HEAD", "POST"):
            return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
        order = self.get_object(request, object_id)
        if order is None:
            raise Http404
        if not self.has_view_permission(request, order):
            raise PermissionDenied
        preview = {"kind": "refund", "user": request.user.pk, "pk": order.pk, "state": order.state,
                   "total": str(order.total), "quantity": order.quantity}
        form = RefundForm(request.POST if request.method == "POST" else None,
                          initial={"token": signing.dumps(preview, salt=TOKEN_SALT)})
        if request.method == "POST" and form.is_valid() and validate_preview(form, preview):
            try:
                with transaction.atomic():
                    refund = refund_order(order.pk, request.user.get_username(), reason=form.cleaned_data["reason"],
                                          expected_state=preview["state"])
                    self.log_change(request, order, f"{refund.get_kind_display()} ¥{refund.amount:.2f}，回执 RF-{refund.pk}")
            except SaleBlocked as exc:
                form.add_error(None, str(exc))
            else:
                self.message_user(request, f"已完成{refund.get_kind_display()}，¥{refund.amount:.2f} 已退回原会员余额。", messages.SUCCESS)
                return HttpResponseRedirect(reverse(f"{self.admin_site.name}:operations_saleorder_change", args=[order.pk]))
        returned = order.state in (SaleOrder.State.DELIVERED, SaleOrder.State.RETURNED)
        return confirmation_page(self, request, order, form, title="全额退货退款" if returned else "未发货全额退款", evidence=(
            ("原商城订单", order.number), ("会员账户", order.account), ("当前状态", order.get_state_display()),
            ("商品", f"{order.product_name} · {order.sku}"), ("原购买数量", order.quantity),
            ("退回原会员余额", f"¥{order.total:.2f}"),
            ("商品处理", f"从会员持有量收回 {order.quantity} 件，并退回商品库存" if returned else "未发货，不改动商品库存或会员持有量"),
        ), explanation="仅支持整单全额退款。余额或库存条件不满足时不会退款。原扣款及发货回执保留，充值返佣不受销售退款影响。",
            submit_label="确认退货并全额退款" if returned else "确认全额退款",
            can_submit=order.state in (SaleOrder.State.PAID, SaleOrder.State.DELIVERED))
