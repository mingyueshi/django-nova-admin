from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from operations.models import BalanceEntry, MemberAccount, PaymentChannel, PaymentReceipt, TopUp


@override_settings(DEBUG=True)
class PaymentReconciliationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())
        cls.user = get_user_model().objects.create_superuser("cashier")

    def setUp(self):
        self.client.force_login(self.user)
        self.order = TopUp.objects.select_related("account", "channel").get(number="RC-1001")
        self.receipt = self.order.receipts.get()

    def reconcile(self, *receipts):
        return self.client.post(reverse("admin:operations_paymentreceipt_changelist"), {
            "action": "reconcile", "_selected_action": [r.pk for r in receipts], "index": "0",
        }, follow=True)

    def test_admin_order_entry_and_posting(self):
        order_data = {"number": "RC-TEST", "account": self.order.account_id,
                      "channel": self.order.channel_id, "amount": "18.29", "_save": "保存"}
        self.assertEqual(self.client.post(reverse("admin:operations_topup_add"), order_data).status_code, 302)
        order = TopUp.objects.get(number="RC-TEST")
        details = self.client.get(reverse("admin:operations_topup_change", args=[order.pk]))
        self.assertContains(details, "登记回执")
        receipt_url = reverse("admin:operations_paymentreceipt_add")
        data = {"order": order.pk, "channel": order.channel_id, "reference": "TEST-PAY",
                "amount": "18.29", "confirmed": "on", "_save": "保存"}
        self.assertEqual(self.client.post(receipt_url, data).status_code, 302)
        self.assertEqual(self.client.post(receipt_url, data).status_code, 200)
        receipt = PaymentReceipt.objects.get(reference="TEST-PAY")
        self.assertContains(self.reconcile(receipt), "已入账 1 笔")
        self.assertContains(self.reconcile(receipt), "已核对，跳过")
        order.refresh_from_db()
        self.assertIsNotNone(order.credited_at)
        entry = BalanceEntry.objects.get(receipt=receipt)
        self.assertEqual((entry.before, entry.after, entry.operator), (Decimal("28.00"), Decimal("46.29"), "cashier"))
        self.assertEqual(order.account.balance, entry.after)
        self.assertContains(self.client.get(reverse("admin:operations_balanceentry_changelist"), {"q": order.number}), "46.29")
        self.assertContains(self.client.get(reverse("admin:operations_paymentchannel_changelist")), "18.29")

    def test_outcomes_and_late_receipts(self):
        channel = self.order.channel
        other_channel = PaymentChannel.objects.exclude(pk=channel.pk).first()
        expected = (
            ("wrong-channel", other_channel, True, self.order.amount, PaymentReceipt.Result.CHANNEL),
            ("not-paid", channel, False, Decimal("0"), PaymentReceipt.Result.UNCONFIRMED),
            ("wrong-amount", channel, True, Decimal("1.20"), PaymentReceipt.Result.AMOUNT),
        )
        for ref, source, confirmed, amount, result in expected:
            receipt = PaymentReceipt.objects.create(order=self.order, channel=source, reference=ref,
                                                    confirmed=confirmed, amount=amount)
            self.reconcile(receipt)
            receipt.refresh_from_db()
            self.assertEqual(receipt.result, result)
        self.assertFalse(BalanceEntry.objects.filter(receipt__order=self.order).exists())
        channel.enabled = False
        channel.save()
        response = self.client.post(reverse("admin:operations_topup_add"), {
            "number": "DISABLED", "account": self.order.account_id, "channel": channel.pk, "amount": "1.00"})
        self.assertIn("channel", response.context["adminform"].form.errors)
        second = PaymentReceipt.objects.create(order=self.order, channel=channel, reference="late", amount=self.order.amount)
        self.reconcile(self.receipt, second)
        second.refresh_from_db()
        self.assertEqual(second.result, PaymentReceipt.Result.DUPLICATE)
        self.assertEqual(BalanceEntry.objects.filter(receipt__order=self.order).count(), 1)

    def test_account_edits_are_audited_and_old_forms_cannot_overwrite_credits(self):
        account = self.order.account
        url = reverse("admin:operations_memberaccount_change", args=[account.pk])
        data = {"balance": "12.50", "loaded_revision": account.revision, "_save": "保存"}
        self.reconcile(self.receipt)
        self.assertEqual(self.client.post(url, data).status_code, 409)
        account.refresh_from_db()
        self.assertEqual(self.client.post(url, {**data, "loaded_revision": account.revision}).status_code, 302)
        adjustment = BalanceEntry.objects.get(account=account, reason="后台调整余额")
        self.assertEqual((adjustment.before, adjustment.after), (Decimal("156.50"), Decimal("12.50")))
        view = self.client.get(reverse("operations:reviews"))
        self.assertEqual(view.context["balance"], Decimal("12.50"))

    def test_permissions_and_retry_after_balance_limit(self):
        viewer = get_user_model().objects.create_user("finance-reader", is_staff=True)
        viewer.user_permissions.add(Permission.objects.get(content_type__app_label="operations", codename="view_paymentreceipt"))
        self.client.force_login(viewer)
        self.assertNotContains(self.reconcile(self.receipt), "核对所选回执并入账")
        self.receipt.refresh_from_db()
        self.assertIsNone(self.receipt.processed_at)
        viewer.user_permissions.add(Permission.objects.get(content_type__app_label="operations", codename="reconcile_paymentreceipt"))
        MemberAccount.objects.filter(pk=self.order.account_id).update(balance=Decimal("99999999.99"))
        self.assertContains(self.reconcile(self.receipt), "超出账户余额上限")
        self.receipt.refresh_from_db()
        self.order.refresh_from_db()
        self.assertIsNone(self.receipt.processed_at)
        self.assertIsNone(self.order.credited_at)
        MemberAccount.objects.filter(pk=self.order.account_id).update(balance=0)
        self.assertContains(self.reconcile(self.receipt), "已入账 1 笔")

    def test_reseed_keeps_posted_money_and_receipts(self):
        self.reconcile(self.receipt)
        models = (TopUp, PaymentReceipt, BalanceEntry, PaymentChannel, MemberAccount)
        before = [list(model.objects.order_by("pk").values()) for model in models]
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(before, [list(model.objects.order_by("pk").values()) for model in models])
