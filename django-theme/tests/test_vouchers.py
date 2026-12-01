from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from operations.models import BalanceEntry, MemberAccount, Voucher, VoucherBatch, VoucherRedemption


@override_settings(DEBUG=True)
class VoucherTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())
        cls.user = get_user_model().objects.create_superuser("voucher-operator")

    def setUp(self):
        self.client.force_login(self.user)
        self.batch = VoucherBatch.objects.get(number="VC-1001")
        self.voucher = self.batch.vouchers.get(sequence=2)
        self.account = MemberAccount.objects.get(customer__member_code="NOVA-DEMO-M001")
        self.claim_url = reverse("admin:operations_voucherredemption_add")

    def issue(self, batch):
        return self.client.post(reverse("admin:operations_voucherbatch_changelist"), {
            "action": "issue", "_selected_action": [batch.pk], "index": "0"}, follow=True)

    def claim(self, code=None, account=None):
        return self.client.post(self.claim_url, {"code": self.voucher.code if code is None else code,
                                                "account": self.account.pk if account is None else account.pk})

    def test_native_batch_create_issue_and_repeat(self):
        data = {"number": "TEST-ISSUE", "amount": "12.35", "quantity": "4", "_save": "保存"}
        self.assertEqual(self.client.post(reverse("admin:operations_voucherbatch_add"), data).status_code, 302)
        batch = VoucherBatch.objects.get(number="TEST-ISSUE")
        self.assertContains(self.issue(batch), "本次生成 4 个")
        codes = set(batch.vouchers.values_list("code", flat=True))
        self.assertEqual(len(codes), 4)
        self.assertContains(self.issue(batch), "跳过已发码批次 1 个")
        self.assertEqual(codes, set(batch.vouchers.values_list("code", flat=True)))
        self.assertEqual(self.client.post(reverse("admin:operations_voucherbatch_change", args=[batch.pk]),
                                          {**data, "amount": "100", "loaded_revision": 1}).status_code, 403)
        page = self.client.get(reverse("admin:operations_voucher_changelist"), {"batch__id__exact": batch.pk})
        self.assertContains(page, "12.35")

    def test_normalized_redemption_creates_one_linked_credit(self):
        form = self.client.get(self.claim_url, {"voucher_id": self.voucher.pk})
        self.assertContains(form, self.voucher.code)
        response = self.claim("  " + self.voucher.code.lower() + " ")
        record = VoucherRedemption.objects.get(voucher=self.voucher)
        self.assertRedirects(response, reverse("admin:operations_voucherredemption_change", args=[record.pk]))
        self.assertEqual((record.account_id, record.amount, record.operator), (self.account.pk, Decimal("20"), "voucher-operator"))
        self.assertEqual((record.credit.before, record.credit.after), (Decimal("28"), Decimal("48")))
        self.assertContains(self.client.get(response.url), reverse("admin:operations_balanceentry_change", args=[record.credit.pk]))
        self.assertContains(self.client.get(reverse("admin:operations_balanceentry_changelist"), {"q": self.voucher.code}), "兑换码入账")
        self.assertContains(self.claim(), "该兑换码已使用")
        self.account.refresh_from_db()
        self.assertEqual((self.account.balance, self.account.revision), (Decimal("48"), 2))

    def test_invalid_inactive_and_overflow_attempts_preserve_the_code(self):
        self.assertContains(self.claim(code="WRONG"), "找不到该兑换码")
        inactive = MemberAccount.objects.get(customer__member_code="NOVA-DEMO-M005")
        self.assertIn("account", self.claim(account=inactive).context["adminform"].form.errors)
        MemberAccount.objects.filter(pk=self.account.pk).update(balance=Decimal("99999999.99"))
        self.assertContains(self.claim(), "兑换码仍可使用")
        self.account.refresh_from_db()
        self.voucher.refresh_from_db()
        self.assertIsNone(self.voucher.redeemed_at)
        self.assertEqual(self.account.revision, 1)
        self.assertFalse(VoucherRedemption.objects.filter(voucher=self.voucher).exists())
        MemberAccount.objects.filter(pk=self.account.pk).update(balance=5)
        self.assertEqual(self.claim().status_code, 302)

    def test_view_issue_and_redeem_permissions_are_separate(self):
        staff = get_user_model().objects.create_user("issuer", is_staff=True)
        perms = Permission.objects.filter(content_type__app_label="operations")
        staff.user_permissions.add(perms.get(codename="view_voucherbatch"))
        self.client.force_login(staff)
        draft = VoucherBatch.objects.get(number="VC-1002")
        self.issue(draft)
        self.assertFalse(draft.vouchers.exists())
        staff.user_permissions.add(perms.get(codename="issue_voucherbatch"))
        self.issue(draft)
        self.assertEqual(draft.vouchers.count(), 5)
        self.assertEqual(self.claim().status_code, 403)
        staff.user_permissions.add(perms.get(codename="add_voucherredemption"))
        self.assertNotContains(self.client.get(self.claim_url, {"voucher_id": self.voucher.pk}), self.voucher.code)
        self.assertEqual(self.claim().status_code, 302)

    def test_reseeding_preserves_codes_receipts_and_balances(self):
        self.claim()
        models = (VoucherBatch, Voucher, VoucherRedemption, MemberAccount, BalanceEntry)
        before = [list(model.objects.order_by("pk").values()) for model in models]
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(before, [list(model.objects.order_by("pk").values()) for model in models])
