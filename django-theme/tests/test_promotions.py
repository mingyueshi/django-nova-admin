from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from operations.models import AgentMovement, Commission, PaymentReceipt, PayoutReceipt, Promoter, Referral, TopUp, Withdrawal
from operations.payments import reconcile_receipt
from operations.promotions import PromotionError, record_payout, review_withdrawal, settle_commission, submit_withdrawal


@override_settings(DEBUG=True)
class PromotionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())
        cls.user = get_user_model().objects.create_superuser("promo-manager")

    def setUp(self):
        self.client.force_login(self.user)
        self.agent = Promoter.objects.get(code="NOVA-AGENT")
        self.referral = Referral.objects.get(promoter=self.agent)
        self.pending = Commission.objects.get(order__number="RC-P1002")
        self.sample_order = TopUp.objects.get(number="RC-P1003")

    def action(self, item, name):
        url = reverse(f"admin:operations_{item._meta.model_name}_changelist")
        return self.client.post(url, {"action": name, "_selected_action": item.pk, "index": 0}, follow=True)

    def balances(self):
        self.agent.refresh_from_db()
        return self.agent.available, self.agent.frozen

    def test_reconcile_snapshots_amount_and_rate_once(self):
        order = self.sample_order
        Promoter.objects.filter(pk=self.agent.pk).update(rate="2.35")
        bad = PaymentReceipt.objects.create(order=order, channel=order.channel, reference="short", amount=1)
        self.assertEqual(reconcile_receipt(bad.pk, "收款人"), PaymentReceipt.Result.AMOUNT)
        self.assertFalse(Commission.objects.filter(order=order).exists())
        good = order.receipts.get(reference="PAY-RC-P1003")
        self.assertContains(self.action(good, "reconcile"), "已入账 1 笔")
        item = Commission.objects.get(order=order)
        self.assertEqual((item.base, item.rate, item.amount), (50, Decimal("2.35"), Decimal("1.18")))
        Promoter.objects.filter(pk=self.agent.pk).update(rate=40)
        duplicate = PaymentReceipt.objects.create(order=order, channel=order.channel, reference="late", amount=order.amount)
        self.assertEqual(reconcile_receipt(duplicate.pk, "收款人"), PaymentReceipt.Result.DUPLICATE)
        self.assertIsNone(reconcile_receipt(good.pk, "收款人"))
        self.assertContains(self.action(item, "settle"), "已办理 1 笔")
        self.assertContains(self.action(item, "settle"), "佣金已结算")
        move = AgentMovement.objects.get(commission=item)
        self.assertEqual(move.available_after - move.available_before, Decimal("1.18"))
        self.assertEqual(move.operator, "promo-manager")
        item.refresh_from_db()
        self.assertEqual((item.rate, item.settled_by), (Decimal("2.35"), "promo-manager"))

    def test_only_positive_commission_on_orders_after_binding(self):
        order = self.sample_order
        older = TopUp.objects.create(number="OLD", account=order.account, channel=order.channel, amount=10,
                                     created_at=self.referral.bound_at - timedelta(seconds=1))
        receipt = PaymentReceipt.objects.create(order=older, channel=older.channel, amount=10, reference="old")
        self.assertEqual(reconcile_receipt(receipt.pk, "收款人"), PaymentReceipt.Result.CREDITED)
        Promoter.objects.filter(pk=self.agent.pk).update(rate=0)
        self.assertEqual(reconcile_receipt(order.receipts.get().pk, "收款人"), PaymentReceipt.Result.CREDITED)
        self.assertFalse(Commission.objects.filter(order__in=[order, older]).exists())

    def test_native_referral_prevents_self_and_duplicate_invitees(self):
        url = reverse("admin:operations_referral_add")
        for member_id in (self.agent.member_id, self.referral.invitee_id):
            response = self.client.post(url, {"promoter": self.agent.pk, "invitee": member_id})
            self.assertIn("invitee", response.context["adminform"].form.errors)
        self.assertEqual(Referral.objects.count(), 1)

    def test_withdrawal_workflow_and_receipt_from_native_admin(self):
        url = reverse("admin:operations_withdrawal_add")
        self.assertEqual(self.client.post(url, {"number": "WD-NEW", "promoter": self.agent.pk, "amount": "3.25"}).status_code, 302)
        item = Withdrawal.objects.get(number="WD-NEW")
        self.assertEqual(self.balances(), (10, 9))
        self.assertContains(self.action(item, "submit"), "已办理 1 笔")
        self.action(item, "submit")
        self.assertEqual(self.balances(), (Decimal("6.75"), Decimal("12.25")))
        self.assertContains(self.action(item, "approve"), "登记凭证")
        self.action(item, "reject")
        self.assertEqual(self.balances(), (Decimal("6.75"), Decimal("12.25")))
        url = reverse("admin:operations_payoutreceipt_add")
        form = self.client.get(url, {"withdrawal": item.pk}).context["adminform"].form
        self.assertEqual(form.initial["withdrawal"], item.pk)
        data = {"withdrawal": item.pk, "reference": "OFFLINE-1"}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(self.client.post(url, data).status_code, 200)
        self.assertEqual(self.balances(), (Decimal("6.75"), 9))
        self.assertEqual(PayoutReceipt.objects.get(withdrawal=item).operator, "promo-manager")
        self.assertEqual(set(AgentMovement.objects.filter(withdrawal=item).values_list("kind", flat=True)), {"hold", "pay"})
        item.refresh_from_db()
        self.assertEqual((item.status, item.submitted_by, item.reviewed_by), ("paid", "promo-manager", "promo-manager"))

    def test_insufficient_balance_and_duplicate_reference_roll_back(self):
        expensive = Withdrawal.objects.create(number="WD-LIMIT", promoter=self.agent, amount="10.01")
        with self.assertRaises(PromotionError):
            submit_withdrawal(expensive.pk, "申请人")
        expensive.refresh_from_db()
        self.assertEqual((expensive.status, expensive.submitted_at), ("draft", None))
        self.assertFalse(AgentMovement.objects.filter(withdrawal=expensive).exists())
        approved = Withdrawal.objects.get(number="WD-1005")
        with self.assertRaisesMessage(PromotionError, "已登记"):
            record_payout(approved.pk, "DEMO-WD-1004", "财务")
        approved.refresh_from_db()
        self.assertEqual(approved.status, "approved")
        with self.assertRaisesMessage(PromotionError, "待打款"):
            record_payout(expensive.pk, "UNUSED", "财务")
        self.assertEqual(self.balances(), (10, 9))
        review_withdrawal(Withdrawal.objects.get(number="WD-1001").pk, "审核人", approve=False)
        self.assertEqual(self.balances(), (15, 4))

    def test_frozen_funds_reserve_capacity_and_cents_can_be_spent_exactly(self):
        Promoter.objects.filter(pk=self.agent.pk).update(available="9999999981.00")
        with self.assertRaises(PromotionError):
            settle_commission(self.pending.pk, "结算人")
        self.pending.refresh_from_db()
        self.assertIsNone(self.pending.settled_at)
        self.assertFalse(AgentMovement.objects.filter(commission=self.pending).exists())
        Promoter.objects.filter(pk=self.agent.pk).update(available=".30")
        for number, amount in (("CENTS-1", ".10"), ("CENTS-2", ".20")):
            item = Withdrawal.objects.create(number=number, amount=amount, promoter=self.agent)
            submit_withdrawal(item.pk, "申请人")
        self.assertEqual(self.balances(), (0, Decimal("9.30")))

    def test_view_only_permissions_and_reseed_preserve_financial_history(self):
        user = get_user_model().objects.create_user("review-only", is_staff=True)
        perms = Permission.objects.filter(content_type__app_label="operations",
                                          codename__in=("view_commission", "view_withdrawal", "review_withdrawal"))
        user.user_permissions.add(*perms)
        self.client.force_login(user)
        self.action(self.pending, "settle")
        self.pending.refresh_from_db()
        self.assertIsNone(self.pending.settled_at)
        item = Withdrawal.objects.get(number="WD-1001")
        self.assertNotContains(self.action(item, "approve"), "登记凭证</a>", html=False)
        self.assertEqual(self.client.post(reverse("admin:operations_payoutreceipt_add"),
                                         {"withdrawal": item.pk, "reference": "NO"}).status_code, 403)
        item.refresh_from_db()
        self.assertEqual((item.status, item.reviewed_by), ("approved", "review-only"))
        models = (Promoter, Referral, Commission, Withdrawal, PayoutReceipt, AgentMovement)
        before = [list(model.objects.order_by("pk").values()) for model in models]
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(before, [list(model.objects.order_by("pk").values()) for model in models])
