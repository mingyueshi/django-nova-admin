from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db.models import F
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from catalog.models import MemberProfile, Product
from operations.models import (
    AgentMovement, BalanceEntry, BusinessReport, Commission, DemoSite, Holding, MemberAccount, OrderCase, OrderEntry,
    PaymentChannel, PaymentReceipt, PaymentReceiptEvent, Promoter, Referral, ReportLine,
    SaleDelivery, SaleOrder, SaleRefund, SiteGroup, TopUp,
)
from operations.payments import BalanceLimit, ConfirmationError, confirm_receipt, reconcile_receipt
from operations.promotions import settle_commission
from operations.reports import refresh_report
from operations.sales import SaleBlocked, deliver_order, pay_order, refund_order


def staff(name, *codenames):
    user = get_user_model().objects.create_user(name, is_staff=True)
    user.user_permissions.add(*Permission.objects.filter(content_type__app_label="operations", codename__in=codenames))
    return user


def records(*models):
    return [list(model._base_manager.order_by("pk").values()) for model in models]


class PaymentConfirmationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        member = MemberProfile.objects.create(member_code="CONFIRM", name="确认会员", joined_at=date(2026, 1, 1))
        cls.account = MemberAccount.objects.create(customer=member, balance=Decimal("28.00"))
        cls.channel = PaymentChannel.objects.create(code="confirm", name="确认渠道")
        cls.other_channel = PaymentChannel.objects.create(code="other", name="其他渠道")
        cls.order = TopUp.objects.create(number="RC-CONFIRM", account=cls.account, channel=cls.channel, amount=Decimal("29.00"))
        cls.receipt = PaymentReceipt.objects.create(order=cls.order, channel=cls.channel, reference="PENDING-0",
                                                   amount=Decimal("0.00"), confirmed=False)
        reconcile_receipt(cls.receipt.pk, "first-reviewer")
        cls.user = get_user_model().objects.create_superuser("confirmation-manager")

    def setUp(self):
        self.receipt.refresh_from_db()
        self.client.force_login(self.user)
        self.url = reverse("admin:operations_paymentreceipt_confirm", args=[self.receipt.pk])

    def confirm(self, **changes):
        return confirm_receipt(self.receipt.pk, **{
            "channel_id": self.channel.pk, "amount": Decimal("29.00"), "evidence_reference": "CONFIRM-29",
            "note": "渠道已确认实收，补充原未确认回执。", "operator": "confirmer", **changes,
        })

    def form_data(self):
        form = self.client.get(self.url).context["form"]
        return {"channel": self.channel.pk, "amount": "29.00", "evidence_reference": "CONFIRM-29",
                "note": "已核验渠道补充凭据。", "confirmed": "on", "token": form.initial["token"]}

    def test_zero_unconfirmed_evidence_is_preserved_and_confirmation_posts_once(self):
        evidence_fields = ("channel_id", "amount", "confirmed", "reference", "received_at", "order_id")
        original = tuple(getattr(self.receipt, field) for field in evidence_fields)
        original_review = self.receipt.processed_at
        event = self.confirm()
        self.receipt.refresh_from_db()
        self.order.refresh_from_db()
        self.account.refresh_from_db()
        self.assertEqual(tuple(getattr(self.receipt, field) for field in evidence_fields), original)
        self.assertEqual((event.previous_result, event.previous_processed_at, event.previous_operator),
                         ("unconfirmed", original_review, "first-reviewer"))
        self.assertEqual((event.result, event.amount, self.receipt.result, self.account.balance),
                         ("credited", Decimal("29.00"), "credited", Decimal("57.00")))
        entry = BalanceEntry.objects.get(receipt=self.receipt)
        self.assertEqual((entry.before, entry.after, self.account.revision), (Decimal("28"), Decimal("57"), 2))
        self.assertIsNotNone(self.order.credited_at)
        before = records(PaymentReceipt, PaymentReceiptEvent, TopUp, MemberAccount, BalanceEntry)
        with self.assertRaisesMessage(ConfirmationError, "已追加确认"):
            self.confirm()
        self.assertIsNone(reconcile_receipt(self.receipt.pk, "repeat"))
        self.assertEqual(records(PaymentReceipt, PaymentReceiptEvent, TopUp, MemberAccount, BalanceEntry), before)

    def test_pending_original_can_receive_confirmation_without_overwriting_it(self):
        PaymentReceipt.objects.filter(pk=self.receipt.pk).update(result="pending", processed_at=None, operator="")
        event = self.confirm()
        self.assertEqual((event.previous_result, event.previous_processed_at, event.previous_operator), ("pending", None, ""))
        self.receipt.refresh_from_db()
        self.assertEqual((self.receipt.amount, self.receipt.confirmed), (Decimal("0"), False))

    def test_mismatched_amount_and_channel_leave_all_records_unchanged(self):
        for change, field in (({"amount": Decimal("28.99")}, "amount"), ({"channel_id": self.other_channel.pk}, "channel")):
            with self.subTest(field=field):
                before = records(PaymentReceipt, PaymentReceiptEvent, TopUp, MemberAccount, BalanceEntry)
                with self.assertRaises(ConfirmationError) as caught:
                    self.confirm(**change)
                self.assertEqual(caught.exception.field, field)
                self.assertEqual(records(PaymentReceipt, PaymentReceiptEvent, TopUp, MemberAccount, BalanceEntry), before)
        PaymentReceipt.objects.filter(pk=self.receipt.pk).update(channel=self.other_channel)
        with self.assertRaisesMessage(ConfirmationError, "原回执及充值订单一致"):
            self.confirm(channel_id=self.other_channel.pk)
        self.assertFalse(PaymentReceiptEvent.objects.exists())

    def test_invalid_evidence_and_subcent_amounts_do_not_claim_the_receipt(self):
        for changes in ({"note": " "}, {"evidence_reference": " "}, {"amount": Decimal("NaN")},
                        {"amount": Decimal("29.001")}, {"amount": -1}):
            with self.subTest(changes=changes):
                with self.assertRaises(ConfirmationError):
                    self.confirm(**changes)
        self.receipt.refresh_from_db()
        self.assertEqual((self.receipt.result, self.receipt.operator), ("unconfirmed", "first-reviewer"))
        self.assertFalse(PaymentReceiptEvent.objects.exists())

    def test_balance_limit_rolls_back_confirmation_claim_and_can_retry(self):
        MemberAccount.objects.filter(pk=self.account.pk).update(balance=Decimal("99999999.99"))
        before = records(PaymentReceipt, PaymentReceiptEvent, TopUp, MemberAccount, BalanceEntry)
        with self.assertRaises(BalanceLimit):
            self.confirm()
        self.assertEqual(records(PaymentReceipt, PaymentReceiptEvent, TopUp, MemberAccount, BalanceEntry), before)
        MemberAccount.objects.filter(pk=self.account.pk).update(balance=Decimal("0.00"))
        self.assertEqual(self.confirm().result, "credited")

    def test_another_receipt_already_credited_makes_late_confirmation_evidence_only(self):
        other = PaymentReceipt.objects.create(order=self.order, channel=self.channel, reference="ALREADY-PAID", amount=29)
        reconcile_receipt(other.pk, "first-cashier")
        balances = records(MemberAccount, BalanceEntry, TopUp)
        event = self.confirm()
        self.assertEqual(event.result, "duplicate")
        self.assertEqual(records(MemberAccount, BalanceEntry, TopUp), balances)
        self.assertEqual(PaymentReceiptEvent.objects.count(), 1)

    def test_confirmation_still_credits_after_channel_stops_accepting_new_orders(self):
        PaymentChannel.objects.filter(pk=self.channel.pk).update(enabled=False)
        self.assertEqual(self.confirm().result, "credited")

    def test_admin_requires_checkbox_valid_preview_and_matching_evidence(self):
        data = self.form_data()
        response = self.client.post(self.url, {**data, "confirmed": ""})
        self.assertIn("confirmed", response.context["form"].errors)
        self.assertFalse(PaymentReceiptEvent.objects.exists())
        response = self.client.post(self.url, {**data, "token": "forged"})
        self.assertContains(response, "确认页已过期或不完整")
        response = self.client.post(self.url, {**data, "amount": "28.00"})
        self.assertIn("amount", response.context["form"].errors)
        self.assertFalse(PaymentReceiptEvent.objects.exists())
        response = self.client.post(self.url, data, follow=True)
        self.assertContains(response, "已追加确认凭据：已入账")
        self.assertContains(response, "CONFIRM-29")
        self.assertContains(response, "0.00")
        replay = self.client.post(self.url, data)
        self.assertContains(replay, "记录已更新")
        self.assertFalse(BeautifulSoup(replay.content, "html.parser").select('#content-main form[method="post"]'))
        self.assertEqual(PaymentReceiptEvent.objects.count(), 1)

    def test_viewer_cannot_confirm_and_confirmation_permission_alone_cannot_read(self):
        viewer = staff("receipt-reader", "view_paymentreceipt")
        self.client.force_login(viewer)
        detail = reverse("admin:operations_paymentreceipt_change", args=[self.receipt.pk])
        self.assertNotContains(self.client.get(detail), "追加确认／更正凭据")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, {}).status_code, 403)
        only_action = staff("receipt-action-only", "confirm_paymentreceipt")
        self.client.force_login(only_action)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        approver = staff("receipt-approver", "view_paymentreceipt", "confirm_paymentreceipt", "view_paymentreceiptevent")
        self.client.force_login(approver)
        self.assertEqual(self.client.post(self.url, self.form_data()).status_code, 302)

    def test_confirmation_preview_is_user_bound_and_post_requires_csrf(self):
        data = self.form_data()
        another = get_user_model().objects.create_superuser("another-confirmer")
        self.client.force_login(another)
        self.assertContains(self.client.post(self.url, data), "记录已更新")
        guarded = Client(enforce_csrf_checks=True)
        guarded.force_login(self.user)
        self.assertEqual(guarded.post(self.url, data).status_code, 403)
        self.assertEqual(self.client.put(self.url).status_code, 405)
        self.assertFalse(PaymentReceiptEvent.objects.exists())

    def test_original_and_confirmation_history_have_no_mutation_routes(self):
        event = self.confirm()
        for model, pk in (("paymentreceipt", self.receipt.pk), ("paymentreceiptevent", event.pk)):
            with self.subTest(model=model):
                url = reverse(f"admin:operations_{model}_change", args=[pk])
                self.assertEqual(self.client.get(url).status_code, 200)
                self.assertEqual(self.client.post(url, {"amount": "1.00"}).status_code, 403)
                self.assertEqual(self.client.post(reverse(f"admin:operations_{model}_delete", args=[pk]), {"post": "yes"}).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:operations_paymentreceiptevent_add")).status_code, 403)


class SaleRefundTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        customer = MemberProfile.objects.create(member_code="REFUND", name="退款会员", joined_at=date(2026, 1, 1))
        cls.account = MemberAccount.objects.create(customer=customer, balance=Decimal("100.00"))
        cls.product = Product.objects.create(name="退款便笺", sku="REFUND", price=Decimal("18.25"), stock=10,
                                             status=Product.Status.ACTIVE)
        cls.order = SaleOrder.objects.create(number="SO-REFUND", account=cls.account, product=cls.product, quantity=2)
        pay_order(cls.order.pk, "cashier")
        cls.user = get_user_model().objects.create_superuser("refund-manager")

    def setUp(self):
        self.client.force_login(self.user)
        self.url = reverse("admin:operations_saleorder_refund", args=[self.order.pk])

    def refund(self, state=SaleOrder.State.PAID):
        return refund_order(self.order.pk, "refunder", reason="完整核对后整单退回。", expected_state=state)

    def snapshot(self):
        return records(SaleOrder, MemberAccount, Product, Holding, BalanceEntry, SaleDelivery, SaleRefund, OrderCase, OrderEntry)

    def form_data(self):
        form = self.client.get(self.url).context["form"]
        return {"reason": "已核对原单及商品去向。", "confirmed": "on", "token": form.initial["token"]}

    def test_paid_stock_failure_refunds_once_closes_case_and_preserves_original_debit(self):
        Product.objects.filter(pk=self.product.pk).update(stock=0)
        self.assertIn("待异常核对", deliver_order(self.order.pk, "dispatcher"))
        debit = list(BalanceEntry.objects.filter(sale=self.order).values())
        refund = self.refund()
        self.order.refresh_from_db()
        self.account.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual((self.order.state, self.account.balance, self.account.revision, self.product.stock),
                         ("refunded", Decimal("100"), 3, 0))
        self.assertEqual((refund.kind, refund.amount, refund.quantity, refund.stock_after), ("refund", Decimal("36.50"), 0, None))
        self.assertEqual((refund.credit.before, refund.credit.after), (Decimal("63.50"), Decimal("100")))
        self.assertEqual(list(BalanceEntry.objects.filter(sale=self.order).values()), debit)
        case = OrderCase.objects.get(sale=self.order)
        self.assertTrue(case.closed)
        self.assertEqual(case.entries.count(), 2)
        self.assertFalse(SaleDelivery.objects.exists())
        self.assertFalse(Holding.objects.exists())
        before = self.snapshot()
        with self.assertRaisesMessage(SaleBlocked, "已退款或状态已变化"):
            self.refund()
        self.assertEqual(self.snapshot(), before)

    def test_full_return_restores_stock_and_debits_holding_with_separate_credit(self):
        deliver_order(self.order.pk, "dispatcher")
        delivery = records(SaleDelivery)
        refund = self.refund(SaleOrder.State.DELIVERED)
        self.order.refresh_from_db()
        self.account.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual((self.order.state, self.account.balance, self.product.stock), ("returned", Decimal("100"), 10))
        self.assertEqual((refund.kind, refund.quantity, refund.stock_before, refund.stock_after, refund.held_before, refund.held_after),
                         ("return", 2, 8, 10, 2, 0))
        self.assertEqual(Holding.objects.get(customer=self.account.customer, product=self.product).quantity, 0)
        self.assertEqual(records(SaleDelivery), delivery)
        self.assertEqual(BalanceEntry.objects.count(), 2)
        before = self.snapshot()
        with self.assertRaises(SaleBlocked):
            self.refund(SaleOrder.State.DELIVERED)
        self.assertEqual(self.snapshot(), before)

    def test_wrong_state_and_stale_paid_preview_cannot_refund_a_dispatched_order(self):
        with self.assertRaisesMessage(SaleBlocked, "只能为已付款"):
            self.refund(SaleOrder.State.UNPAID)
        deliver_order(self.order.pk, "dispatcher")
        before = self.snapshot()
        with self.assertRaisesMessage(SaleBlocked, "状态已变化"):
            self.refund()
        self.assertEqual(self.snapshot(), before)

    def test_holding_shortage_rolls_back_balance_stock_state_and_revision(self):
        deliver_order(self.order.pk, "dispatcher")
        Holding.objects.update(quantity=1)
        before = self.snapshot()
        with self.assertRaisesMessage(SaleBlocked, "会员持有量不足"):
            self.refund(SaleOrder.State.DELIVERED)
        self.assertEqual(self.snapshot(), before)

    def test_missing_holding_rolls_back_every_posting(self):
        deliver_order(self.order.pk, "dispatcher")
        Holding.objects.all().delete()
        before = self.snapshot()
        with self.assertRaisesMessage(SaleBlocked, "会员持有量不足"):
            self.refund(SaleOrder.State.DELIVERED)
        self.assertEqual(self.snapshot(), before)

    def test_stock_limit_and_recycled_product_do_not_refund_money(self):
        deliver_order(self.order.pk, "dispatcher")
        Product.objects.filter(pk=self.product.pk).update(stock=2147483647)
        before = self.snapshot()
        with self.assertRaisesMessage(SaleBlocked, "库存上限"):
            self.refund(SaleOrder.State.DELIVERED)
        self.assertEqual(self.snapshot(), before)
        Product.objects.filter(pk=self.product.pk).delete()
        before = self.snapshot()
        with self.assertRaisesMessage(SaleBlocked, "回收站"):
            self.refund(SaleOrder.State.DELIVERED)
        self.assertEqual(self.snapshot(), before)

    def test_balance_overflow_keeps_delivery_and_all_stock_unchanged(self):
        deliver_order(self.order.pk, "dispatcher")
        MemberAccount.objects.filter(pk=self.account.pk).update(balance=Decimal("99999999.99"))
        before = self.snapshot()
        with self.assertRaisesMessage(SaleBlocked, "会员余额上限"):
            self.refund(SaleOrder.State.DELIVERED)
        self.assertEqual(self.snapshot(), before)

    def test_legacy_credit_residue_can_receive_refund_exactly_at_balance_limit(self):
        product = Product.objects.create(name="分币退款", sku="REFUND-CENTS", price=Decimal(".03"), stock=1, status="active")
        order = SaleOrder.objects.create(number="SO-CENTS", account=self.account, product=product, quantity=1)
        pay_order(order.pk, "cashier")
        MemberAccount.objects.filter(pk=self.account.pk).update(balance=Decimal("99999999.95"))
        MemberAccount.objects.filter(pk=self.account.pk).update(balance=F("balance") + Decimal(".01"))
        refund = refund_order(order.pk, "refunder", reason="分币全额退款", expected_state=SaleOrder.State.PAID)
        self.account.refresh_from_db()
        self.assertEqual((refund.credit.before, refund.credit.after, self.account.balance),
                         (Decimal("99999999.96"), Decimal("99999999.99"), Decimal("99999999.99")))

    def test_inconsistent_payment_or_delivery_evidence_cannot_create_a_refund(self):
        BalanceEntry.objects.filter(sale=self.order).update(after=Decimal("63.49"))
        before = self.snapshot()
        with self.assertRaisesMessage(SaleBlocked, "扣款凭据不完整"):
            self.refund()
        self.assertEqual(self.snapshot(), before)
        BalanceEntry.objects.filter(sale=self.order).update(after=Decimal("63.50"))
        deliver_order(self.order.pk, "dispatcher")
        SaleDelivery.objects.filter(order=self.order).update(held_after=1)
        before = self.snapshot()
        with self.assertRaisesMessage(SaleBlocked, "发货凭据不完整"):
            self.refund(SaleOrder.State.DELIVERED)
        self.assertEqual(self.snapshot(), before)

    def test_sale_refund_does_not_reverse_the_topup_commission_or_agent_balance(self):
        member = MemberProfile.objects.create(member_code="REFERRER", name="推广会员", joined_at=date(2026, 1, 1))
        agent = Promoter.objects.create(member=member, code="refund-promo", rate=Decimal("10"))
        Referral.objects.create(promoter=agent, invitee=self.account.customer)
        channel = PaymentChannel.objects.create(code="refund-topup", name="充值渠道")
        topup = TopUp.objects.create(number="REFUND-TOPUP", account=self.account, channel=channel, amount=Decimal("100"))
        receipt = PaymentReceipt.objects.create(order=topup, channel=channel, reference="REFUND-0", amount=0, confirmed=False)
        confirm_receipt(receipt.pk, channel_id=channel.pk, amount=Decimal("100"), evidence_reference="REFUND-100",
                        note="补充充值实收凭据", operator="cashier")
        commission = Commission.objects.get(order=topup)
        settle_commission(commission.pk, "settler")
        before = records(Commission, Promoter, AgentMovement, TopUp)
        self.refund()
        self.assertEqual(records(Commission, Promoter, AgentMovement, TopUp), before)
        self.assertEqual((commission.base, commission.amount), (Decimal("100"), Decimal("10")))

    def test_refund_admin_preview_cancel_checkbox_and_state_changes_are_safe(self):
        before = self.snapshot()
        preview = self.client.get(self.url)
        self.assertContains(preview, "取消并返回原单")
        self.assertContains(preview, "¥36.50")
        self.assertEqual(self.snapshot(), before)
        data = self.form_data()
        response = self.client.post(self.url, {**data, "confirmed": ""})
        self.assertIn("confirmed", response.context["form"].errors)
        deliver_order(self.order.pk, "dispatcher")
        before = self.snapshot()
        self.assertContains(self.client.post(self.url, data), "记录已更新")
        self.assertEqual(self.snapshot(), before)
        response = self.client.post(self.url, self.form_data(), follow=True)
        self.assertContains(response, "已完成退货退款")
        self.assertEqual(SaleRefund.objects.count(), 1)
        closed = self.client.get(self.url)
        self.assertContains(closed, "当前状态不能再执行此操作")
        self.assertFalse(BeautifulSoup(closed.content, "html.parser").select('#content-main form[method="post"]'))

    def test_refund_permission_is_separate_and_history_is_readonly(self):
        viewer = staff("refund-viewer", "view_saleorder", "pay_saleorder", "deliver_saleorder")
        self.client.force_login(viewer)
        detail = reverse("admin:operations_saleorder_change", args=[self.order.pk])
        self.assertNotContains(self.client.get(detail), "未发货全额退款")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, {}).status_code, 403)
        approver = staff("refund-approver", "view_saleorder", "refund_saleorder", "view_salerefund", "view_balanceentry")
        self.client.force_login(approver)
        self.assertEqual(self.client.post(self.url, self.form_data()).status_code, 302)
        self.client.force_login(self.user)
        refund = SaleRefund.objects.get(order=self.order)
        self.assertEqual(self.client.get(reverse("admin:operations_salerefund_change", args=[refund.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse("admin:operations_salerefund_change", args=[refund.pk]), {"amount": "1"}).status_code, 403)
        self.assertEqual(self.client.post(reverse("admin:operations_salerefund_delete", args=[refund.pk]), {"post": "yes"}).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:operations_salerefund_add")).status_code, 403)

    def test_refund_post_rejects_forged_token_and_missing_csrf(self):
        data = self.form_data()
        self.assertContains(self.client.post(self.url, {**data, "token": "forged"}), "确认页已过期或不完整")
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(self.url, data).status_code, 403)
        self.assertEqual(self.client.put(self.url).status_code, 405)
        self.assertFalse(SaleRefund.objects.exists())

    def test_refund_report_uses_refund_period_and_original_order_group(self):
        old_group = SiteGroup.objects.create(name="原分组")
        new_group = SiteGroup.objects.create(name="新分组")
        site = DemoSite.objects.create(name="测试店", domain="refund.example.test", group=old_group)
        SaleOrder.objects.filter(pk=self.order.pk).update(site=site, site_group=old_group)
        deliver_order(self.order.pk, "dispatcher")
        yesterday = timezone.now() - timedelta(days=1)
        BalanceEntry.objects.filter(sale=self.order).update(recorded_at=yesterday)
        SaleDelivery.objects.filter(order=self.order).update(recorded_at=yesterday)
        DemoSite.objects.filter(pk=site.pk).update(group=new_group)
        self.refund(SaleOrder.State.DELIVERED)
        report = BusinessReport.objects.create(period="day", start=timezone.localdate())
        refresh_report(report.pk, "reporter")
        line = ReportLine.objects.get(report=report, site=site)
        self.assertEqual((line.site_group_id, line.paid_count, line.paid_amount, line.refund_count,
                          line.refund_amount, line.return_count, line.net_sales_amount),
                         (old_group.pk, 0, Decimal("0"), 1, Decimal("36.50"), 1, Decimal("-36.50")))
        response = self.client.get(reverse("admin:operations_businessreport_change", args=[report.pk]))
        page = BeautifulSoup(response.content, "html.parser")
        for label in ("商城退款", "退货入库"):
            link = page.select_one(".nova-grouped-table").find("a", string=label)
            records_page = self.client.get(link["href"])
            self.assertEqual(records_page.status_code, 200)
            self.assertEqual([item.pk for item in records_page.context["cl"].result_list], [self.order.pk])
        before = records(ReportLine)
        refresh_report(report.pk, "again")
        self.assertEqual(records(ReportLine), before)


@override_settings(DEBUG=True)
class FinancialSeedTests(TestCase):
    def test_rc1004_zero_evidence_can_be_corrected_and_new_finance_story_is_repeatable(self):
        call_command("seed_demo", stdout=StringIO())
        receipt = PaymentReceipt.objects.get(order__number="RC-1004")
        self.assertEqual((receipt.amount, receipt.confirmed, receipt.result), (Decimal("0.00"), False, "unconfirmed"))
        event = confirm_receipt(receipt.pk, channel_id=receipt.channel_id, amount=Decimal("29.00"),
                                evidence_reference="RC-1004-CONFIRMED", note="渠道后续确认到账 29.00 元。", operator="reviewer")
        receipt.refresh_from_db()
        self.assertEqual((event.amount, receipt.amount, receipt.confirmed), (Decimal("29.00"), Decimal("0.00"), False))
        self.assertEqual(list(SaleOrder.objects.filter(number__startswith="SO-F").order_by("number").values_list("state", flat=True)),
                         ["paid", "delivered", "refunded", "returned"])
        self.assertTrue(OrderCase.objects.filter(sale__number="SO-F1001", closed=False).exists())
        models = (TopUp, PaymentReceipt, PaymentReceiptEvent, SaleOrder, SaleDelivery, SaleRefund, BalanceEntry,
                  Product, Holding, MemberAccount, OrderCase, OrderEntry, BusinessReport, ReportLine)
        before = records(*models)
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(records(*models), before)
