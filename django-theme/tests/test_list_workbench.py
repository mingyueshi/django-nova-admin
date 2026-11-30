from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import Product
from nova_admin.preferences import SESSION_KEY


class ProductListWorkbenchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser("list-workbench")
        cls.product = Product.objects.create(name="示例加长款桌面收纳盒", sku="DEMO-1", price=20, status="draft")
        Product.objects.create(name="示例挂钩", sku="DEMO-2", price=30, status="active")

    def setUp(self):
        self.client.force_login(self.user)
        self.url = reverse("admin:catalog_product_changelist")

    def page(self, query=None, url=None):
        response = self.client.get(url or self.url, query or {})
        self.assertEqual(response.status_code, 200)
        return BeautifulSoup(response.content, "html.parser")

    def test_opt_in_does_not_replace_search_filters_or_native_post(self):
        soup = self.page({"q": "收纳", "status__exact": "draft"})
        self.assertIn("nova-list-workbench", soup.body["class"])
        self.assertEqual(len(soup.select("#changelist-filter")), 1)
        self.assertIsNone(soup.select_one("form #changelist-filter"))
        self.assertEqual(soup.select_one("#changelist-search input[name=status__exact]")["value"], "draft")
        self.assertEqual(soup.select_one("#changelist-form input.action-select")["value"], str(self.product.pk))
        self.assertIsNotNone(soup.select_one("#changelist-form input[name=csrfmiddlewaretoken]"))
        self.assertEqual(len(soup.select("[data-nova-workbench-active]")), 1)

    def test_empty_has_clear_path_without_fake_table_or_action(self):
        soup = self.page({"q": "not-in-inventory"})
        self.assertEqual(soup.select_one(".nova-workbench-empty a")["href"], "?")
        self.assertIsNone(soup.select_one("#result_list, #changelist-form .actions"))
        self.assertIsNotNone(self.page().select_one("#result_list"))

    def test_native_popup_and_other_models_keep_existing_layout(self):
        self.assertNotIn("nova-list-workbench", self.page({"_popup": "1"}).body["class"])
        self.assertNotIn("nova-list-workbench", self.page(url=reverse("admin:catalog_category_changelist")).body["class"])
        session = self.client.session
        session[SESSION_KEY] = "native"
        session.save()
        soup = self.page({"q": "not-in-inventory"})
        self.assertNotIn("nova-list-workbench", soup.body["class"])
        self.assertIsNone(soup.select_one(".nova-workbench-empty, [data-nova-workbench-active]"))

    @override_settings(NOVA_ADMIN_ENABLED=False)
    def test_disabled_preserves_native_filter_and_search(self):
        soup = self.page({"status__exact": "draft"})
        self.assertNotIn("nova-list-workbench", soup.body["class"])
        self.assertIsNotNone(soup.select_one("#changelist-filter"))
        self.assertIsNotNone(soup.select_one("#changelist-search input[name=status__exact]"))

    def test_desk_has_one_native_add_link_and_respects_view_only(self):
        from django.contrib.auth.models import Permission

        soup = self.page({"status__exact": "draft"})
        desk = soup.select_one(".catalog-desk-head")
        self.assertEqual(desk.select_one("h1").get_text(strip=True), "商品工作台")
        self.assertEqual(len(soup.select(".object-tools .addlink")), 1)
        self.assertTrue(desk.select_one(".addlink")["href"].startswith(reverse("admin:catalog_product_add")))
        self.assertIn("1 条匹配", soup.select_one(".catalog-desk-count").get_text(strip=True))
        self.assertEqual(len(desk.select(".nova-task-menu")), 1)

        reader = get_user_model().objects.create_user("workbench-viewer", is_staff=True)
        reader.user_permissions.add(Permission.objects.get(
            content_type__app_label="catalog", codename="view_product"
        ))
        self.client.force_login(reader)
        desk = self.page().select_one(".catalog-desk-head")
        self.assertIsNotNone(desk)
        self.assertIsNone(desk.select_one(".addlink"))


    def test_demo_sidebar_icons_do_not_change_link_names(self):
        soup = self.page()
        sidebar = soup.select_one("#nav-sidebar")
        self.assertEqual(soup.select_one("#toggle-nav-sidebar")["aria-controls"], "nav-sidebar")
        self.assertEqual(sidebar.select_one(".nova-nav-home").get_text(strip=True), "工作台")
        current = sidebar.select_one('[data-nova-nav-model="product"] a[aria-current="page"]')
        self.assertEqual(current.get_text(strip=True), "商品")
        self.assertEqual(current.select_one("svg")["aria-hidden"], "true")
