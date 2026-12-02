from datetime import date
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.demo_roles import ROLE_PERMISSIONS
from catalog.models import MemberProfile, Product
from operations.models import BalanceEntry, Holding, MemberAccount, PaymentChannel, PaymentReceipt, SaleOrder, TopUp, Withdrawal


@override_settings(DEBUG=True)
class DemoRoleCommandTests(TestCase):
    def configure(self, prefix="role-test"):
        output = StringIO()
        call_command("configure_demo_roles", prefix=prefix, stdout=output)
        return output.getvalue()

    def test_creates_only_explicit_staff_roles_with_unusable_passwords(self):
        output = self.configure()
        self.assertEqual(get_user_model().objects.count(), 3)
        self.assertEqual(Group.objects.count(), 3)
        for role, expected in ROLE_PERMISSIONS.items():
            user = get_user_model().objects.get(username=f"role-test-{role}")
            self.assertTrue(user.is_staff)
            self.assertTrue(user.is_active)
            self.assertFalse(user.is_superuser)
            self.assertFalse(user.has_usable_password())
            self.assertFalse(user.user_permissions.exists())
            self.assertEqual(user.get_all_permissions(), expected)
            self.assertFalse(any(name.startswith("auth.") for name in expected))
            self.assertIn(user.username, output)
        self.assertIn("No password was generated or reset", output)

    def test_repeat_preserves_passwords_and_every_existing_permission(self):
        self.configure()
        reader = get_user_model().objects.get(username="role-test-reader")
        reader.set_password("test-only-user-supplied-secret")
        reader.save(update_fields=["password"])
        unrelated = get_user_model().objects.create_user("existing-staff", password="unrelated-secret", is_staff=True)
        unrelated.user_permissions.add(Permission.objects.get(content_type__app_label="auth", codename="view_group"))
        users = list(get_user_model().objects.order_by("pk").values())
        memberships = list(get_user_model().groups.through.objects.order_by("pk").values())
        group_perms = list(Group.permissions.through.objects.order_by("pk").values())
        direct_perms = list(get_user_model().user_permissions.through.objects.order_by("pk").values())
        self.assertEqual(self.configure().count("[unchanged]"), 3)
        self.assertEqual(list(get_user_model().objects.order_by("pk").values()), users)
        self.assertEqual(list(get_user_model().groups.through.objects.order_by("pk").values()), memberships)
        self.assertEqual(list(Group.permissions.through.objects.order_by("pk").values()), group_perms)
        self.assertEqual(list(get_user_model().user_permissions.through.objects.order_by("pk").values()), direct_perms)

    def test_existing_account_collision_rolls_back_new_roles_and_preserves_account(self):
        user = get_user_model().objects.create_user("role-test-approver", password="existing-password", is_staff=True)
        user.user_permissions.add(Permission.objects.get(content_type__app_label="auth", codename="change_user"))
        before = get_user_model().objects.values().get(pk=user.pk)
        permission_ids = set(user.user_permissions.values_list("pk", flat=True))
        with self.assertRaisesMessage(CommandError, "different access"):
            self.configure()
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertFalse(Group.objects.exists())
        self.assertEqual(get_user_model().objects.values().get(pk=user.pk), before)
        self.assertEqual(set(user.user_permissions.values_list("pk", flat=True)), permission_ids)

    def test_existing_group_collision_is_preserved_and_rolls_back_new_accounts(self):
        group = Group.objects.create(name="role-test / approver")
        group.permissions.add(Permission.objects.get(content_type__app_label="auth", codename="change_user"))
        before = set(group.permissions.values_list("pk", flat=True))
        with self.assertRaisesMessage(CommandError, "different permissions"):
            self.configure()
        self.assertEqual(Group.objects.count(), 1)
        self.assertFalse(get_user_model().objects.exists())
        self.assertEqual(set(group.permissions.values_list("pk", flat=True)), before)

    def test_existing_role_access_drift_is_not_silently_repaired(self):
        self.configure()
        user = get_user_model().objects.get(username="role-test-operator")
        extra = Group.objects.create(name="existing-extra-access")
        user.groups.add(extra)
        before = set(user.groups.values_list("pk", flat=True))
        with self.assertRaisesMessage(CommandError, "different access"):
            self.configure()
        self.assertEqual(set(user.groups.values_list("pk", flat=True)), before)

    def test_missing_permission_rejects_without_partial_groups(self):
        Permission.objects.get(content_type__app_label="operations", codename="refund_saleorder").delete()
        with self.assertRaisesMessage(CommandError, "Run migrate"):
            self.configure()
        self.assertFalse(Group.objects.exists())
        self.assertFalse(get_user_model().objects.exists())

    def test_nonlocal_settings_and_invalid_prefixes_are_rejected(self):
        with override_settings(DEBUG=False), self.assertRaisesMessage(CommandError, "local DEBUG=True SQLite"):
            self.configure()
        with patch("catalog.management.commands.configure_demo_roles.connection.vendor", "postgresql"):
            with self.assertRaisesMessage(CommandError, "local DEBUG=True SQLite"):
                self.configure()
        for prefix in ("", "Existing User", "../staff", "ADMIN", "9start", "a" * 41):
            with self.subTest(prefix=prefix), self.assertRaisesMessage(CommandError, "--prefix"):
                self.configure(prefix)
        self.assertFalse(Group.objects.exists())
        self.assertFalse(get_user_model().objects.exists())


@override_settings(DEBUG=True)
class DemoRoleWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())
        call_command("configure_demo_roles", prefix="workflow", stdout=StringIO())
        cls.roles = {role: get_user_model().objects.get(username=f"workflow-{role}") for role in ROLE_PERMISSIONS}
        cls.member = MemberProfile.objects.create(member_code="ROLE-CHAIN", name="角色链路会员", joined_at=date(2026, 1, 1))
        cls.account = MemberAccount.objects.create(customer=cls.member)
        cls.product = Product.objects.create(name="角色链路商品", sku="ROLE-CHAIN", price=Decimal("10.00"), stock=5)
        cls.channel = PaymentChannel.objects.get(code="demo-counter")

    def login(self, role):
        self.client.force_login(self.roles[role])

    def action(self, model, action, item):
        return self.client.post(reverse(f"admin:operations_{model}_changelist"), {
            "action": action, "_selected_action": item.pk, "index": "0",
        }, follow=True)

    def test_admin_navigation_shares_records_but_exposes_role_specific_add_links(self):
        for role in self.roles:
            with self.subTest(role=role):
                self.login(role)
                page = self.client.get(reverse("admin:index"))
                models = {model["object_name"]: model for app in page.context["available_apps"] for model in app["models"]}
                self.assertTrue({"Product", "MemberAccount", "PaymentReceipt", "SaleOrder", "BusinessReport",
                                 "PaymentReceiptEvent", "SaleRefund", "ProductCollection"}.issubset(models))
                self.assertNotIn("User", models)
                self.assertNotIn("Group", models)
                self.assertEqual(bool(models["Product"].get("add_url")), role == "operator")
                self.assertEqual(bool(models["TopUp"].get("add_url")), role == "operator")
                self.assertEqual(bool(models["ProductCollection"].get("add_url")), role == "operator")
                for name in ("MemberAccount", "PaymentReceiptEvent", "SaleRefund", "BalanceEntry"):
                    self.assertFalse(models[name].get("add_url"))

    def test_action_menus_separate_operation_and_approval(self):
        menus = {
            "saleorder": {"reader": set(), "operator": {"pay", "dispatch", "cancel"}, "approver": set()},
            "paymentreceipt": {"reader": set(), "operator": set(), "approver": {"reconcile"}},
            "withdrawal": {"reader": set(), "operator": {"submit"}, "approver": {"approve", "reject"}},
        }
        for role in self.roles:
            self.login(role)
            for model, expected in menus.items():
                with self.subTest(role=role, model=model):
                    page = self.client.get(reverse(f"admin:operations_{model}_changelist"))
                    self.assertEqual(page.status_code, 200)
                    soup = BeautifulSoup(page.content, "html.parser")
                    actions = {node["value"] for node in soup.select('select[name="action"] option') if node["value"]}
                    self.assertEqual(actions, expected[role])

    def test_same_product_topup_and_sale_chain_uses_distinct_actors(self):
        publication = reverse("admin:catalog_product_publication", args=[self.product.pk])
        self.login("operator")
        self.assertEqual(self.client.post(publication, {"action": "submit", "request_id": 0}).status_code, 302)
        application = self.product.publication_requests.get()
        self.assertEqual(self.client.post(publication, {"action": "approve", "request_id": application.pk}).status_code, 403)
        self.login("reader")
        self.assertEqual(self.client.post(publication, {"action": "approve", "request_id": application.pk}).status_code, 403)
        self.login("approver")
        self.assertEqual(self.client.post(publication, {"action": "submit", "request_id": application.pk}).status_code, 403)
        self.assertEqual(self.client.post(publication, {"action": "approve", "request_id": application.pk}).status_code, 302)
        application.refresh_from_db()
        self.assertEqual((application.submitted_by, application.reviewed_by), (self.roles["operator"], self.roles["approver"]))

        self.login("operator")
        self.assertEqual(self.client.post(reverse("admin:operations_topup_add"), {
            "number": "ROLE-TOPUP", "account": self.account.pk, "channel": self.channel.pk, "amount": "20.00", "_save": "保存",
        }).status_code, 302)
        topup = TopUp.objects.get(number="ROLE-TOPUP")
        self.assertEqual(self.client.post(reverse("admin:operations_paymentreceipt_add"), {
            "order": topup.pk, "channel": self.channel.pk, "reference": "ROLE-RECEIPT",
            "amount": "20.00", "confirmed": "on", "_save": "保存",
        }).status_code, 302)
        receipt = PaymentReceipt.objects.get(reference="ROLE-RECEIPT")
        self.action("paymentreceipt", "reconcile", receipt)
        receipt.refresh_from_db()
        self.assertIsNone(receipt.processed_at)
        self.login("approver")
        self.action("paymentreceipt", "reconcile", receipt)
        receipt.refresh_from_db()
        self.assertEqual((receipt.result, receipt.operator), (PaymentReceipt.Result.CREDITED, "workflow-approver"))

        self.login("operator")
        self.assertEqual(self.client.post(reverse("admin:operations_saleorder_add"), {
            "number": "ROLE-SALE", "account": self.account.pk, "product": self.product.pk, "quantity": 2, "_save": "保存",
        }).status_code, 302)
        order = SaleOrder.objects.get(number="ROLE-SALE")
        self.login("approver")
        self.action("saleorder", "pay", order)
        order.refresh_from_db()
        self.assertEqual(order.state, SaleOrder.State.UNPAID)
        self.login("operator")
        self.action("saleorder", "pay", order)
        self.action("saleorder", "dispatch", order)
        order.refresh_from_db()
        self.account.refresh_from_db()
        self.assertEqual((order.state, self.account.balance), (SaleOrder.State.DELIVERED, Decimal("0.00")))
        self.assertEqual(Holding.objects.get(customer=self.member, product=self.product).quantity, 2)
        self.assertEqual(order.debit.operator, "workflow-operator")
        self.assertEqual(order.delivery.operator, "workflow-operator")
        self.login("reader")
        page = self.client.get(reverse("admin:operations_saleorder_change", args=[order.pk]))
        self.assertContains(page, "ROLE-SALE")
        self.assertNotContains(page, 'name="_save"')
        self.assertEqual(BalanceEntry.objects.filter(account=self.account).count(), 2)

    def test_native_create_update_and_history_posts_are_denied_outside_role(self):
        for role in ("reader", "approver"):
            self.login(role)
            for model in ("operations_topup", "operations_saleorder", "catalog_product", "catalog_productcollection"):
                with self.subTest(role=role, model=model):
                    self.assertEqual(self.client.post(reverse(f"admin:{model}_add"), {}).status_code, 403)
        for role in self.roles:
            self.login(role)
            self.assertEqual(self.client.post(reverse("admin:operations_memberaccount_change", args=[self.account.pk]),
                                              {"balance": "100000", "loaded_revision": 1}).status_code, 403)
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("0.00"))

    def test_confirmation_and_refund_links_and_direct_posts_require_approver(self):
        receipt = PaymentReceipt.objects.get(order__number="RC-1004")
        order = SaleOrder.objects.get(number="SO-1004")
        routes = (
            (reverse("admin:operations_paymentreceipt_confirm", args=[receipt.pk]),
             reverse("admin:operations_paymentreceipt_change", args=[receipt.pk])),
            (reverse("admin:operations_saleorder_refund", args=[order.pk]),
             reverse("admin:operations_saleorder_change", args=[order.pk])),
        )
        before = list(BalanceEntry.objects.order_by("pk").values())
        for role in self.roles:
            self.login(role)
            for endpoint, detail in routes:
                with self.subTest(role=role, endpoint=endpoint):
                    page = self.client.get(detail)
                    self.assertEqual(page.status_code, 200)
                    if role == "approver":
                        self.assertContains(page, endpoint)
                        self.assertEqual(self.client.get(endpoint).status_code, 200)
                    else:
                        self.assertNotContains(page, endpoint)
                        self.assertEqual(self.client.get(endpoint).status_code, 403)
                        self.assertEqual(self.client.post(endpoint, {"confirm": "yes"}).status_code, 403)
        self.assertEqual(list(BalanceEntry.objects.order_by("pk").values()), before)

    def test_withdrawal_submission_review_and_payout_are_separate_steps(self):
        withdrawal = Withdrawal.objects.get(number="WD-1002")
        self.login("reader")
        self.action("withdrawal", "submit", withdrawal)
        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.status, Withdrawal.Status.DRAFT)
        self.login("operator")
        self.action("withdrawal", "submit", withdrawal)
        self.action("withdrawal", "approve", withdrawal)
        withdrawal.refresh_from_db()
        self.assertEqual((withdrawal.status, withdrawal.submitted_by), (Withdrawal.Status.PENDING, "workflow-operator"))
        self.login("approver")
        self.action("withdrawal", "approve", withdrawal)
        withdrawal.refresh_from_db()
        self.assertEqual((withdrawal.status, withdrawal.reviewed_by), (Withdrawal.Status.APPROVED, "workflow-approver"))
        payout = reverse("admin:operations_payoutreceipt_add")
        self.assertEqual(self.client.post(payout, {"withdrawal": withdrawal.pk, "reference": "ROLE-PAYOUT"}).status_code, 403)
        self.login("operator")
        self.assertEqual(self.client.post(payout, {"withdrawal": withdrawal.pk, "reference": "ROLE-PAYOUT"}).status_code, 302)
        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.status, Withdrawal.Status.PAID)
