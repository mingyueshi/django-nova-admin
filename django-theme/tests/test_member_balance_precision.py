from datetime import date
from decimal import Decimal

from django.db import connection
from django.db.models import F
from django.test import TestCase

from catalog.models import MemberProfile, Product
from operations.models import (
    BalanceEntry, MemberAccount, PaymentChannel, PaymentReceipt, SaleOrder, TopUp,
    Voucher, VoucherBatch, VoucherRedemption,
)
from operations.payments import BalanceLimit, reconcile_receipt
from operations.sales import SaleBlocked, pay_order
from operations.vouchers import RedemptionError, issue_batch, redeem_voucher


class MemberBalancePrecisionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        member = MemberProfile.objects.create(member_code="CENTS", name="分币会员", joined_at=date(2026, 1, 1))
        cls.account = MemberAccount.objects.create(customer=member, balance=Decimal("0.30"))
        cls.product = Product.objects.create(name="分币商品", sku="CENTS", price=Decimal("0.10"),
                                             stock=10, status=Product.Status.ACTIVE)
        cls.channel = PaymentChannel.objects.create(code="cents", name="分币渠道")

    def raw_balance(self):
        # DecimalField conversion hides SQLite's binary-float residue.
        with connection.cursor() as cursor:
            cursor.execute("SELECT balance FROM operations_memberaccount WHERE id = %s", [self.account.pk])
            return Decimal(str(cursor.fetchone()[0]))

    def set_balance(self, balance):
        MemberAccount.objects.filter(pk=self.account.pk).update(balance=Decimal(balance))

    def legacy_balance(self, *, credit):
        # Reproduce persisted values made by the old SQL, independently of posting code.
        self.set_balance("99999999.95" if credit else "0.30")
        delta = Decimal("0.01") if credit else Decimal("-0.10")
        MemberAccount.objects.filter(pk=self.account.pk).update(balance=F("balance") + delta)
        if connection.vendor == "sqlite":
            expected_raw = "99999999.96000001" if credit else "0.19999999999999998"
            self.assertEqual(self.raw_balance(), Decimal(expected_raw))

    def assert_balance(self, balance, revision):
        self.account.refresh_from_db()
        self.assertEqual((self.account.balance, self.account.revision), (Decimal(balance), revision))
        self.assertEqual(self.raw_balance(), Decimal(balance))

    def sale(self, number, quantity):
        return SaleOrder.objects.create(number=number, account=self.account, product=self.product, quantity=quantity)

    def receipt(self, number, amount):
        order = TopUp.objects.create(number=number, account=self.account, channel=self.channel, amount=Decimal(amount))
        return PaymentReceipt.objects.create(order=order, channel=self.channel, reference=number, amount=Decimal(amount))

    def voucher(self, number, amount):
        batch = VoucherBatch.objects.create(number=number, amount=Decimal(amount), quantity=1)
        issue_batch(batch.pk, "issuer")
        return Voucher.objects.get(batch=batch)

    def test_successive_debits_spend_exact_cents_once(self):
        first, second = self.sale("PAY-1", 1), self.sale("PAY-2", 2)
        self.assertEqual(pay_order(first.pk, "cashier"), "已付款")
        self.assert_balance("0.20", 2)
        self.assertEqual(pay_order(second.pk, "cashier"), "已付款")
        self.assert_balance("0.00", 3)
        self.assertEqual(list(BalanceEntry.objects.order_by("pk").values_list("before", "after")),
                         [(Decimal("0.30"), Decimal("0.20")), (Decimal("0.20"), Decimal("0.00"))])
        self.assertIn("已跳过", pay_order(second.pk, "retry"))
        self.assert_balance("0.00", 3)
        self.assertEqual(BalanceEntry.objects.count(), 2)

    def test_legacy_debit_residue_can_be_spent_in_full(self):
        self.legacy_balance(credit=False)
        order = self.sale("LEGACY-PAY", 2)
        self.assertEqual(pay_order(order.pk, "cashier"), "已付款")
        self.assert_balance("0.00", 2)
        order.refresh_from_db()
        self.assertEqual(order.state, SaleOrder.State.PAID)
        entry = BalanceEntry.objects.get(sale=order)
        self.assertEqual((entry.before, entry.after), (Decimal("0.20"), Decimal("0.00")))

    def test_legacy_debit_still_rejects_insufficient_funds_and_rolls_back_claim(self):
        self.legacy_balance(credit=False)
        before = self.raw_balance()
        order = self.sale("TOO-MUCH", 3)
        with self.assertRaisesMessage(SaleBlocked, "余额不足"):
            pay_order(order.pk, "cashier")
        order.refresh_from_db()
        self.account.refresh_from_db()
        self.assertEqual((order.state, self.account.revision, self.raw_balance()),
                         (SaleOrder.State.UNPAID, 1, before))
        self.assertFalse(BalanceEntry.objects.exists())

    def test_successive_topups_reach_exact_balance_limit(self):
        self.set_balance("99999999.95")
        for number, amount, balance, revision in (
            ("TOPUP-1", "0.01", "99999999.96", 2), ("TOPUP-2", "0.03", "99999999.99", 3),
        ):
            with self.subTest(amount=amount):
                receipt = self.receipt(number, amount)
                self.assertEqual(reconcile_receipt(receipt.pk, "cashier"), PaymentReceipt.Result.CREDITED)
                self.assert_balance(balance, revision)
        self.assertEqual(BalanceEntry.objects.count(), 2)

    def test_legacy_credit_residue_allows_topup_to_limit_only_once(self):
        self.legacy_balance(credit=True)
        receipt = self.receipt("LEGACY-TOPUP", "0.03")
        self.assertEqual(reconcile_receipt(receipt.pk, "cashier"), PaymentReceipt.Result.CREDITED)
        self.assert_balance("99999999.99", 2)
        entry = BalanceEntry.objects.get(receipt=receipt)
        self.assertEqual((entry.before, entry.after), (Decimal("99999999.96"), Decimal("99999999.99")))
        self.assertIsNone(reconcile_receipt(receipt.pk, "retry"))
        duplicate = PaymentReceipt.objects.create(order=receipt.order, channel=self.channel,
                                                   reference="DUPLICATE", amount=Decimal("0.03"))
        self.assertEqual(reconcile_receipt(duplicate.pk, "retry"), PaymentReceipt.Result.DUPLICATE)
        self.assert_balance("99999999.99", 2)
        self.assertEqual(BalanceEntry.objects.count(), 1)

    def test_legacy_credit_still_rejects_topup_overflow_and_rolls_back_claims(self):
        self.legacy_balance(credit=True)
        before = self.raw_balance()
        receipt = self.receipt("OVERFLOW", "0.04")
        with self.assertRaises(BalanceLimit):
            reconcile_receipt(receipt.pk, "cashier")
        receipt.refresh_from_db()
        receipt.order.refresh_from_db()
        self.account.refresh_from_db()
        self.assertEqual((receipt.result, receipt.processed_at, receipt.operator, receipt.order.credited_at),
                         (PaymentReceipt.Result.PENDING, None, "", None))
        self.assertEqual((self.account.revision, self.raw_balance()), (1, before))
        self.assertFalse(BalanceEntry.objects.exists())

    def test_successive_vouchers_reach_exact_balance_limit(self):
        self.set_balance("99999999.95")
        for number, amount, balance, revision in (
            ("CODE-1", "0.01", "99999999.96", 2), ("CODE-2", "0.03", "99999999.99", 3),
        ):
            with self.subTest(amount=amount):
                voucher = self.voucher(number, amount)
                redeem_voucher(voucher.code, self.account.pk, "cashier")
                self.assert_balance(balance, revision)
        self.assertEqual((BalanceEntry.objects.count(), VoucherRedemption.objects.count()), (2, 2))

    def test_legacy_credit_residue_allows_voucher_to_limit_only_once(self):
        self.legacy_balance(credit=True)
        voucher = self.voucher("LEGACY-CODE", "0.03")
        redemption = redeem_voucher(voucher.code, self.account.pk, "cashier")
        self.assert_balance("99999999.99", 2)
        self.assertEqual((redemption.credit.before, redemption.credit.after),
                         (Decimal("99999999.96"), Decimal("99999999.99")))
        with self.assertRaisesMessage(RedemptionError, "已使用"):
            redeem_voucher(voucher.code, self.account.pk, "retry")
        self.assert_balance("99999999.99", 2)
        self.assertEqual((BalanceEntry.objects.count(), VoucherRedemption.objects.count()), (1, 1))

    def test_legacy_credit_still_rejects_voucher_overflow_without_consuming_code(self):
        self.legacy_balance(credit=True)
        before = self.raw_balance()
        voucher = self.voucher("OVERFLOW-CODE", "0.04")
        with self.assertRaisesMessage(RedemptionError, "余额上限"):
            redeem_voucher(voucher.code, self.account.pk, "cashier")
        voucher.refresh_from_db()
        self.account.refresh_from_db()
        self.assertIsNone(voucher.redeemed_at)
        self.assertEqual((self.account.revision, self.raw_balance()), (1, before))
        self.assertFalse(VoucherRedemption.objects.exists())
        self.assertFalse(BalanceEntry.objects.exists())
