from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.template import Context, Template
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils.safestring import mark_safe

from catalog.models import Product
from nova_admin.preferences import SESSION_KEY


class WorkspaceComponentTests(SimpleTestCase):
    def test_plain_text_and_unknown_tone_do_not_become_markup(self):
        template = Template(
            '{% include "nova_admin/workspace_status.html" %}'
            '{% include "nova_admin/workspace_details.html" %}'
            '{% include "nova_admin/workspace_empty.html" %}'
        )
        text = mark_safe('<b>plain value</b>')
        soup = BeautifulSoup(template.render(Context({
            "tone": '" extra="injected',
            "label": text,
            "heading": text,
            "details": [{"label": text, "value": text}],
        })), "html.parser")
        self.assertFalse(soup.select("b"))
        self.assertEqual(soup.select_one(".nova-workspace__status")["data-tone"], "neutral")
        self.assertEqual(soup.select_one("dd").get_text(), text)


class WorkspaceDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.viewer = get_user_model().objects.create_user(username="workspace-viewer", is_staff=True)
        cls.viewer.user_permissions.add(Permission.objects.get(
            content_type__app_label="catalog", codename="view_product",
        ))
        cls.other_staff = get_user_model().objects.create_user(username="workspace-no-permission", is_staff=True)
        for index in range(13):
            Product.objects.create(
                name=f"工作页测试商品 {index:02d}", sku=f"WORKSPACE-{index:02d}",
                price="12345.67", stock=15, status=Product.Status.ACTIVE,
            )
        Product.objects.create(name="其他类型", sku="OUTSIDE", price="1.00")

    def setUp(self):
        self.lookup = reverse("admin:catalog_product_workspace")
        self.receipt = reverse("admin:catalog_product_workspace_receipt")

    def parse(self, response):
        self.assertEqual(response.status_code, 200)
        return BeautifulSoup(response.content, "html.parser")

    def test_real_query_pagination_and_receipt_route(self):
        self.client.force_login(self.viewer)
        lookup = self.parse(self.client.get(self.lookup, {"q": "WORKSPACE", "ignored": "omit"}))
        self.assertEqual(len(lookup.select("h1")), 1)
        self.assertEqual(len(lookup.select(".nova-workspace__table tbody tr")), 12)
        self.assertEqual(lookup.select_one('[role="region"]')["tabindex"], "0")
        self.assertEqual(lookup.select_one("tbody .nova-workspace__status")["data-tone"], "success")
        search = lookup.select_one('input[name="q"]')
        self.assertEqual(lookup.select_one(f'label[for="{search["id"]}"]').get_text(), "商品名或 SKU")
        next_page = lookup.find("a", string="下一页")["href"]
        self.assertEqual(parse_qs(urlsplit(next_page).query), {"q": ["WORKSPACE"], "p": ["2"]})
        second = self.parse(self.client.get(self.lookup + next_page))
        self.assertEqual(len(second.select(".nova-workspace__table tbody tr")), 1)
        self.assertEqual(second.select_one('.nova-workspace__table tbody th[scope="row"]').get_text(), "工作页测试商品 12")
        receipt_link = lookup.find("a", string="查看回执示例")
        self.assertEqual(receipt_link["href"], self.receipt)
        receipt = self.parse(self.client.get(receipt_link["href"]))
        self.assertIn("DEMO-0001", receipt.select_one("dl").get_text())
        self.assertEqual(receipt.find("a", string="返回商品查询")["href"], self.lookup)
        self.assertFalse(receipt.select(".nova-workspace form"))
        self.assertEqual(Product.objects.count(), 14)

    def test_empty_results_do_not_emit_a_blank_focusable_region(self):
        self.client.force_login(self.viewer)
        page = self.parse(self.client.get(self.lookup, {"q": "没有这类商品"}))
        self.assertIsNotNone(page.select_one(".nova-workspace__empty"))
        self.assertIsNone(page.select_one(".nova-workspace__scroll"))

    def test_auth_permissions_and_methods_stay_in_the_host(self):
        for url in (self.lookup, self.receipt):
            with self.subTest(url=url):
                self.client.logout()
                self.assertEqual(self.client.get(url).status_code, 302)
                self.client.force_login(self.other_staff)
                self.assertEqual(self.client.get(url).status_code, 403)
                self.client.force_login(self.viewer)
                self.assertEqual(self.client.post(url).status_code, 405)
                self.assertEqual(self.client.head(url).status_code, 200)

    def test_styles_are_page_local_with_native_and_disabled_fallback(self):
        self.client.force_login(self.viewer)
        for mode in ("light", "dark", "auto", "native"):
            with self.subTest(mode=mode):
                session = self.client.session
                session[SESSION_KEY] = mode
                session.save()
                page = self.client.get(self.receipt)
                self.assertEqual(page.status_code, 200)
                self.assertContains(page, "预览已完成")
                if mode == "native":
                    self.assertNotContains(page, "nova_admin/workspace.css")
                else:
                    self.assertContains(page, "nova_admin/workspace.css", count=1)
        session = self.client.session
        session[SESSION_KEY] = "light"
        session.save()
        self.assertNotContains(self.client.get(reverse("admin:catalog_product_changelist")), "nova_admin/workspace.css")
        with override_settings(NOVA_ADMIN_ENABLED=False):
            self.assertNotContains(self.client.get(self.receipt), "nova_admin/workspace.css")
