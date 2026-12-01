from io import StringIO

from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import Category, Product
from operations.models import Application, Batch, DemoSite, Feed, OrderCase, Review


class OperationsDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with override_settings(DEBUG=True):
            call_command("seed_demo", stdout=StringIO())
        cls.admin = get_user_model().objects.create_superuser("ops-demo", password=None)

    def setUp(self):
        self.client.force_login(self.admin)

    def url(self, name, *args):
        return reverse("operations:" + name, args=args)

    def test_operations_sidebar_and_directory_group_every_visible_model_once(self):
        response = self.client.get(reverse("admin:app_list", args=["operations"]))
        soup = BeautifulSoup(response.content, "html.parser")
        sidebar = soup.select_one('[data-nova-nav-section="operations"]')
        menus = sidebar.select("details.nova-nav-group")
        directory = soup.select("#content-main .nova-dashboard-app")
        self.assertEqual(len(menus), 8)
        self.assertEqual([menu.select_one("summary .nova-nav-label").text for menu in menus],
                         [menu.select_one("summary span").text for menu in directory])
        visible = []
        for menu, card in zip(menus, directory):
            links = [a["href"] for a in menu.select("th a")]
            self.assertEqual(links, [a["href"] for a in card.select(".nova-dashboard-model-name a")])
            self.assertEqual(menu.select_one(".nova-nav-count").text, str(len(links)))
            visible.extend(links)
        expected = [model["admin_url"] for model in response.context["app_list"][0]["models"]]
        self.assertCountEqual(visible, expected)
        self.assertEqual(len(set(visible)), len(visible))
        home = BeautifulSoup(self.client.get(reverse("admin:index")).content, "html.parser")
        card = home.select_one("#content-main > .app-operations")
        self.assertEqual([s.span.text for s in card.select(":scope > details > summary")],
                         [menu.select_one("summary .nova-nav-label").text for menu in menus])
        self.assertEqual([a["href"] for a in card.select(".nova-dashboard-model-name a")], visible)

    def test_report_viewer_sees_only_their_group_and_no_add_action(self):
        viewer = get_user_model().objects.create_user("report-menu-reader", is_staff=True)
        viewer.user_permissions.add(Permission.objects.get(content_type__app_label="operations",
                                                          codename="view_businessreport"))
        self.client.force_login(viewer)
        list_url = reverse("admin:operations_businessreport_changelist")
        directory = BeautifulSoup(self.client.get(reverse("admin:app_list", args=["operations"])).content, "html.parser")
        self.assertEqual([a["href"] for a in directory.select("#content-main .nova-dashboard-model-name a")], [list_url])
        self.assertFalse(directory.select('#content-main a[href$="/add/"]'))
        page = BeautifulSoup(self.client.get(list_url).content, "html.parser")
        menus = page.select('[data-nova-nav-section="operations"] .nova-nav-group')
        self.assertEqual([menu["data-nova-nav-app"] for menu in menus], ["operations/reports"])
        self.assertTrue(menus[0].has_attr("open"))
        self.assertEqual(menus[0].select_one('[aria-current="page"]')["href"], list_url)
        self.assertFalse(menus[0].select(".nova-nav-add"))

    def test_directory_sample_pages_and_batch_drilldown(self):
        sections = ("prices", "settings", "cases", "plans", "apps", "sites", "reviews", "catalogue")
        directory = self.client.get(reverse("admin:app_list", args=["operations"]))
        self.assertContains(directory, reverse("admin:operations_ordercase_changelist"))
        for section in sections:
            with self.subTest(section=section):
                self.assertEqual(self.client.get(self.url(section)).status_code, 200)
        compare = self.client.get(self.url("prices"), {"q": "KEYBOARD"})
        self.assertContains(compare, "Halo 无线键盘")
        for state in ("采样滞后", "正常", "缺报价"):
            self.assertContains(compare, state)
        batch = Batch.objects.get(feed__name="潮汐指数")
        self.assertContains(self.client.get(self.url("batch", batch.pk)), "该样本无已完成成交")
        self.assertContains(self.client.get(self.url("prices"), {"q": "unknown-sku"}), "没有匹配")
        case = OrderCase.objects.get(number="EX-1001")
        filtered = self.client.get(self.url("cases"), {"issue": "stock"})
        self.assertContains(filtered, case.number)
        self.assertContains(filtered, f'href="{self.url("case", case.pk)}?issue=stock"')
        self.assertNotContains(filtered, "EX-1002")
        self.assertContains(self.client.get(self.url("case", case.pk)), "TX-8101")

    def test_config_and_site_preview_do_not_write_and_stale_form_cannot_overwrite(self):
        site = DemoSite.objects.get(domain="studio.example.test")
        url = self.url("setting", site.pk)
        params = {"revision": site.revision, "usd_rate": "7.250", "markup": "10", "stale_hours": 12}
        self.assertContains(self.client.post(url, {**params, "action": "preview"}), "398.75")
        invalid = self.client.post(url, {**params, "usd_rate": "0", "action": "save"})
        self.assertContains(invalid, "#id_usd_rate")
        site.refresh_from_db()
        self.assertEqual(site.revision, 1)
        self.assertEqual(self.client.post(url, {**params, "action": "save"}).status_code, 302)
        self.assertEqual(self.client.post(url, {**params, "action": "save"}).status_code, 409)
        appearance = self.url("site", site.pk)
        data = {"revision": 2, "theme": "forest", "maintenance": "on"}
        self.assertContains(self.client.post(appearance, {**data, "action": "preview"}), "店铺维护中", count=2)
        self.assertNotContains(self.client.get(appearance), "店铺维护中")
        self.assertRedirects(self.client.post(appearance, {**data, "action": "save"}), appearance)
        self.assertContains(self.client.get(appearance), "店铺维护中", count=2)

    def test_plan_receipts_are_durable_and_resume_preserves_progress(self):
        plan = Feed.objects.get(name="云集市场")
        url = self.url("plan", plan.pk)

        def act(action):
            plan.refresh_from_db()
            return self.client.post(url, {"action": action, "revision": plan.revision})

        self.assertEqual(act("resume").status_code, 400)
        self.assertEqual(act("trial").status_code, 302)
        self.assertEqual(plan.batches.get(kind="trial").quotes.count(), 3)
        self.assertEqual(act("resume").status_code, 302)
        self.assertEqual(act("cycle").status_code, 302)
        self.assertEqual(self.client.post(url, {"action": "cycle", "revision": plan.revision}).status_code, 409)
        self.assertEqual(act("pause").status_code, 302)
        self.assertEqual(act("cycle").status_code, 400)
        self.assertEqual(act("resume").status_code, 302)
        self.assertEqual(act("cycle").status_code, 302)
        plan.refresh_from_db()
        self.assertEqual(plan.cursor, 2)
        self.assertEqual(plan.batches.filter(kind="cycle").count(), 2)

    def test_credentials_display_once_and_audit_diagnostic_results(self):
        app = Application.objects.first()
        url = self.url("app", app.pk)
        issued = self.client.post(url, {"revision": 1, "action": "issue"})
        token = issued.context["token"]
        self.assertIn("no-store", issued.headers["Cache-Control"])
        self.assertNotContains(self.client.get(url), token)
        self.assertNotIn(token, str(Application.objects.values().get(pk=app.pk)))
        rotated = self.client.post(url, {"revision": 2, "action": "rotate"})
        self.assertNotEqual(token, rotated.context["token"])
        for revision, action in ((3, "check"), (4, "revoke"), (5, "check")):
            self.assertEqual(self.client.post(url, {"revision": revision, "action": action, "candidate": rotated.context["token"]}).status_code, 302)
        self.assertContains(self.client.get(url), "401")
        self.assertContains(self.client.get(url), "200，凭据有效")

    def test_review_blocks_unsettled_completion_and_records_actor_once(self):
        pending = Review.objects.get(number="RV-2001")
        clear = Review.objects.get(number="RV-2002")
        data = {"revision": 1, "decision": "reviewed", "note": "已核对"}
        self.assertContains(self.client.post(self.url("review", pending.pk), data), "仍有未结事项")
        url = self.url("review", clear.pk)
        self.assertRedirects(self.client.post(url, data), url)
        self.assertEqual(self.client.post(url, data).status_code, 409)
        clear.refresh_from_db()
        self.assertEqual(clear.decisions.count(), 1)
        self.assertEqual(clear.decisions.get().operator, self.admin.username)
        self.assertEqual(clear.status, "reviewed")

    def test_category_search_includes_descendants_and_status(self):
        root = Category.objects.get(slug="nova-demo-design")
        leaf = Category.objects.get(slug="nova-demo-travel")
        url = self.url("catalogue")
        self.assertEqual(self.client.get(url, {"branch": root.pk}).context["results"].paginator.count, 11)
        self.assertEqual(self.client.get(url, {"branch": leaf.pk}).context["results"].paginator.count, 3)
        product = Product.objects.get(sku="NOVA-DEMO-BACKPACK")
        filtered = self.client.get(url, {"branch": root.pk, "q": "BACKPACK", "status": product.status})
        self.assertEqual(list(filtered.context["results"]), [product])

    def test_permissions_and_anonymous_next(self):
        site = DemoSite.objects.first()
        url = self.url("setting", site.pk)
        staff = get_user_model().objects.create_user("ops-reader", is_staff=True)
        staff.user_permissions.add(Permission.objects.get(content_type__app_label="operations", codename="view_demosite"))
        self.client.force_login(staff)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertNotContains(self.client.get(url), "保存到本站")
        self.assertEqual(self.client.post(url, {"action": "save"}).status_code, 403)
        self.assertEqual(self.client.get(self.url("cases")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("admin:app_list", args=["operations"])),
                               reverse("admin:operations_ordercase_changelist"))
        self.client.logout()
        self.assertRedirects(self.client.get(url), reverse("admin:login") + "?next=" + url)

    def test_native_source_edit_then_collect_preserves_original_snapshot(self):
        from operations.models import Quote, SourceOffer

        offer = SourceOffer.objects.get(feed__name="云集市场", product__sku="NOVA-DEMO-KEYBOARD")
        url = reverse("admin:operations_sourceoffer_change", args=[offer.pk])
        self.assertContains(self.client.get(url), "来源报价时间")
        response = self.client.post(url, {"feed": offer.feed_id, "product": offer.product_id, "amount": "397.50",
                                          "sampled_at_0": "2026-11-30", "sampled_at_1": "10:00:00",
                                          "note": "供应商调价", "_save": "保存"})
        self.assertEqual(response.status_code, 302)
        plan = offer.feed
        for action in ("trial", "resume", "cycle"):
            self.assertEqual(self.client.post(self.url("plan", plan.pk), {
                "action": action, "revision": plan.revision}).status_code, 302)
            plan.refresh_from_db()
        records = Quote.objects.filter(product=offer.product, batch__feed=plan)
        self.assertEqual(str(records.get(batch__kind="seed").amount), "389.00")
        self.assertEqual(str(records.get(batch__kind="cycle").amount), "397.50")
        self.assertContains(self.client.get(self.url("prices"), {"sku": offer.product.sku}), "397.50")
        self.assertContains(self.client.get(reverse("admin:operations_quote_changelist")), "供应商调价")

    def test_order_receipt_and_settlement_feed_the_workflow(self):
        from operations.models import Holding, MemberAccount

        order = OrderCase.objects.get(number="EX-1001")
        response = self.client.post(reverse("admin:operations_orderentry_add"), {
            "order": order.pk, "kind": "stock", "reference": "WH-A-101", "detail": "库房已签收",
            "recorded_at_0": "2090-01-01", "recorded_at_1": "12:00:00", "_save": "保存"})
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.client.get(self.url("case", order.pk)), "WH-A-101")
        review = Review.objects.get(customer=order.customer)
        data = {"revision": review.revision, "decision": "reviewed", "note": "结清后完成核对"}
        self.assertContains(self.client.post(self.url("review", review.pk), data), "仍有未结事项")
        MemberAccount.objects.filter(customer=order.customer).update(balance=0)
        Holding.objects.filter(customer=order.customer).update(quantity=0)
        order.closed = True
        order.save(update_fields=["closed"])
        self.assertNotContains(self.client.get(self.url("cases")), order.number)
        self.assertEqual(self.client.post(self.url("review", review.pk), data).status_code, 302)
        self.assertContains(self.client.get(reverse("admin:operations_reviewdecision_changelist")), "完成核对")

    def test_native_versioned_record_and_site_listings(self):
        from operations.models import SiteProduct

        app = Application.objects.first()
        url = reverse("admin:operations_application_change", args=[app.pk])
        self.assertContains(self.client.get(url), "loaded_revision")
        data = {"name": app.name, "scope": "只读报价", "loaded_revision": 1, "_save": "保存"}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(self.client.post(url, data).status_code, 409)
        app.refresh_from_db()
        self.assertEqual(app.scope, "只读报价")
        site = DemoSite.objects.first()
        product = Product.objects.get(sku="NOVA-DEMO-POUCH")
        SiteProduct.objects.create(site=site, product=product, position=1)
        self.assertContains(self.client.get(self.url("site", site.pk)), product.name, count=2)

    def test_registered_tables_and_workflow_permissions(self):
        from django.apps import apps
        from operations.models import OrderEntry

        for model in apps.get_app_config("operations").get_models():
            with self.subTest(model=model):
                url = reverse(f"admin:operations_{model._meta.model_name}_changelist")
                self.assertEqual(self.client.get(url).status_code, 200)
        staff = get_user_model().objects.create_user("receipt-reader", is_staff=True)
        staff.user_permissions.add(Permission.objects.get(content_type__app_label="operations", codename="view_orderentry"))
        self.client.force_login(staff)
        row = OrderEntry.objects.first()
        self.assertEqual(self.client.get(reverse("admin:operations_orderentry_change", args=[row.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse("admin:operations_orderentry_add"), {}).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:operations_application_changelist")).status_code, 403)
