from datetime import date
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import MemberProfile, Product
from operations.models import BalanceEntry, Holding, MemberAccount, OrderCase, Review, SaleDelivery, SaleOrder


class SaleOrderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        customer = MemberProfile.objects.create(member_code="BUYER", name="测试会员", joined_at=date(2026, 1, 1))
        cls.account = MemberAccount.objects.create(customer=customer, balance=Decimal("100.00"))
        cls.product = Product.objects.create(name="便笺", sku="MEMO", price="18.25", stock=3, status=Product.Status.ACTIVE)
        cls.admin = get_user_model().objects.create_superuser("sales-operator")

    def setUp(self):
        self.client.force_login(self.admin)

    def place(self, number="DEMO-001", quantity=2, **extras):
        return self.client.post(reverse("admin:operations_saleorder_add"), {
            "number": number, "account": self.account.pk, "product": self.product.pk,
            "quantity": quantity, "_save": "保存", **extras,
        })

    def act(self, action, order):
        return self.client.post(reverse("admin:operations_saleorder_changelist"), {
            "action": action, "_selected_action": [order.pk], "index": "0",
        }, follow=True)

    def test_native_checkout_freezes_prices_and_posts_payment_and_delivery_once(self):
        self.assertEqual(self.place(unit_price="0.01", total="0.02", state="delivered").status_code, 302)
        order = SaleOrder.objects.get(number="DEMO-001")
        self.assertEqual((order.state, order.unit_price, order.total), ("unpaid", Decimal("18.25"), Decimal("36.50")))
        Product.objects.filter(pk=self.product.pk).update(name="新版便笺", price="29", sku="NEW-MEMO")
        self.assertContains(self.act("dispatch", order), "不在待发货状态")
        self.assertContains(self.act("pay", order), "已付款 1 笔")
        self.assertContains(self.act("pay", order), "不在待付款状态")
        self.account.refresh_from_db()
        entry = BalanceEntry.objects.get(sale=order)
        self.assertEqual((entry.before, entry.after, self.account.balance),
                         (Decimal("100"), Decimal("63.50"), Decimal("63.50")))
        self.assertContains(self.act("dispatch", order), "已发货 1 笔")
        self.act("dispatch", order)
        order.refresh_from_db()
        self.product.refresh_from_db()
        delivery = SaleDelivery.objects.get(order=order)
        self.assertEqual((order.state, order.sku, order.product_name, self.product.stock), ("delivered", "MEMO", "便笺", 1))
        self.assertEqual((delivery.stock_before, delivery.stock_after, delivery.held_before, delivery.held_after), (3, 1, 0, 2))
        self.assertEqual(Holding.objects.get(customer=self.account.customer, product=self.product).quantity, 2)
        self.assertContains(self.client.get(reverse("admin:operations_saleorder_change", args=[order.pk])), "sales-operator")
        self.assertContains(self.client.get(reverse("admin:operations_balanceentry_changelist"), {"q": order.number}), "-36.50")

    def test_stock_case_retries_reuse_the_case_and_do_not_double_count_open_orders(self):
        self.place()
        order = SaleOrder.objects.get()
        review = Review.objects.create(number="TEST-RV", customer=self.account.customer)
        self.act("pay", order)
        Product.objects.filter(pk=self.product.pk).update(stock=0)
        self.assertContains(self.act("dispatch", order), "待异常核对")
        self.act("dispatch", order)
        self.assertEqual(review.evidence(), (Decimal("63.50"), 0, 1))
        case = OrderCase.objects.get(sale=order)
        self.assertFalse(case.closed)
        self.assertEqual(case.entries.count(), 1)
        self.assertFalse(SaleDelivery.objects.exists())
        self.assertFalse(Holding.objects.exists())
        detail = self.client.get(reverse("operations:case", args=[case.pk]))
        self.assertContains(detail, reverse("admin:operations_saleorder_change", args=[order.pk]))
        self.assertContains(detail, "会员余额已支付 ¥36.50")
        Product.objects.filter(pk=self.product.pk).update(stock=2)
        self.act("dispatch", order)
        case.refresh_from_db()
        self.assertTrue(case.closed)
        self.assertEqual(case.entries.count(), 2)
        self.assertEqual(review.evidence(), (Decimal("63.50"), 2, 0))
        self.assertEqual(BalanceEntry.objects.filter(sale=order).count(), 1)

    def test_failed_debit_and_cancel_release_the_unpaid_order(self):
        self.assertContains(self.client.get(reverse("admin:operations_saleorder_add")), "¥18.25 · 可售 3 件")
        self.assertIn("quantity", self.place(quantity=4).context["adminform"].form.errors)
        self.place()
        order = SaleOrder.objects.get()
        MemberAccount.objects.filter(pk=self.account.pk).update(balance=1)
        self.assertContains(self.act("pay", order), "余额不足")
        self.assertFalse(BalanceEntry.objects.exists())
        self.act("cancel", order)
        self.act("pay", order)
        order.refresh_from_db()
        self.assertEqual((order.state, order.cancelled_by), ("cancelled", "sales-operator"))
        self.assertIsNotNone(order.cancelled_at)
        self.product.delete()
        self.assertIn("product", self.place("RECYCLED").context["adminform"].form.errors)

    def test_holding_limit_rolls_back_stock_and_keeps_payment(self):
        self.place()
        order = SaleOrder.objects.get()
        self.act("pay", order)
        Holding.objects.create(customer=self.account.customer, product=self.product, quantity=2147483647)
        self.assertContains(self.act("dispatch", order), "持有量上限")
        self.product.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual((self.product.stock, order.state), (3, "paid"))
        self.assertFalse(SaleDelivery.objects.exists())
        self.assertTrue(OrderCase.objects.filter(sale=order, closed=False).exists())

    def test_actions_have_independent_permissions_and_paid_orders_cannot_be_cancelled(self):
        self.place()
        order = SaleOrder.objects.get()
        user = get_user_model().objects.create_user("cashier", is_staff=True)
        for codename in ("view_saleorder", "pay_saleorder"):
            user.user_permissions.add(Permission.objects.get(content_type__app_label="operations", codename=codename))
        self.client.force_login(user)
        self.act("pay", order)
        self.act("dispatch", order)
        order.refresh_from_db()
        self.assertEqual(order.state, "paid")
        self.assertFalse(SaleDelivery.objects.exists())
        self.client.force_login(self.admin)
        self.assertContains(self.act("cancel", order), "不在待付款状态")

    @override_settings(DEBUG=True)
    def test_seed_stages_are_persisted_and_never_replayed(self):
        call_command("seed_demo", stdout=StringIO())
        orders = SaleOrder.objects.filter(number__startswith="SO-1").order_by("number")
        self.assertEqual(list(orders.values_list("state", flat=True)), ["unpaid", "paid", "delivered", "paid"])
        self.assertTrue(OrderCase.objects.filter(sale__number="SO-1004", closed=False).exists())
        models = (SaleOrder, SaleDelivery, BalanceEntry, Product, Holding, MemberAccount, OrderCase)
        before = [list(model.objects.order_by("pk").values()) for model in models]
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(before, [list(model.objects.order_by("pk").values()) for model in models])
