from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bs4 import BeautifulSoup
from django.apps import apps
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import Product, Tag
from nova_admin.preferences import SESSION_KEY


class ListWorkspaceStylesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser("list-visual", password=None)
        Product.objects.create(sku="LIST-POLISH", name="Example", price="10.00", status="active")

    def test_lists_keep_real_filter_search_and_batch_controls(self):
        self.client.force_login(self.user)
        url = reverse("admin:catalog_product_changelist")
        response = self.client.get(url, {"status__exact": "active"})
        self.assertContains(response, "nova_admin/list-workspace.css", count=1)
        soup = BeautifulSoup(response.content, "html.parser")
        self.assertIsNotNone(soup.select_one('#changelist-search input[name="q"]'))
        self.assertTrue(soup.select("#changelist-filter li.selected a"))
        self.assertIsNotNone(soup.select_one('#changelist-form select[name="action"]'))
        self.assertIsNotNone(soup.select_one('#changelist-form input[name="_selected_action"]'))
        self.assertIsNotNone(soup.select_one('a.addlink[href^="/admin/catalog/product/add/"]'))
        self.assertNotContains(self.client.get(reverse("admin:index")), "nova_admin/list-workspace.css")
        session = self.client.session
        session[SESSION_KEY] = "native"
        session.save()
        self.assertNotContains(self.client.get(url), "nova_admin/list-workspace.css")

    def test_plain_changelist_distinguishes_empty_table_and_no_matches(self):
        self.client.force_login(self.user)
        url = reverse("admin:catalog_tag_changelist")

        def page(params=None):
            response = self.client.get(url, params or {})
            self.assertEqual(response.status_code, 200)
            return BeautifulSoup(response.content, "html.parser")

        empty = page({"o": "1"})
        self.assertEqual(empty.select_one("#changelist-form .nova-workbench-empty").get_text(strip=True), "暂无数据")
        self.assertIsNone(empty.select_one(".nova-workbench-empty a, #changelist-form .actions"))
        self.assertIsNotNone(empty.select_one(".object-tools .addlink"))
        self.assertIsNotNone(empty.select_one("#changelist-form .paginator"))
        self.assertIsNone(page({"_popup": "1"}).select_one(".nova-workbench-empty"))

        Tag.objects.create(name="Example", slug="example")
        for params in ({"q": "absent"}, {"slug__exact": "absent"}):
            with self.subTest(params=params):
                filtered = page(params)
                self.assertEqual(filtered.select_one(".nova-workbench-empty strong").get_text(), "没有匹配的记录")
                self.assertEqual(filtered.select_one(".nova-workbench-empty a")["href"], "?")
                self.assertIsNone(filtered.select_one("#result_list, #changelist-form .actions"))
        self.assertIsNotNone(page().select_one("#result_list"))

    def test_preserves_host_result_template_with_its_own_empty_state(self):
        self.client.force_login(self.user)
        with TemporaryDirectory() as directory:
            template = Path(directory) / "admin/catalog/tag/change_list_results.html"
            template.parent.mkdir(parents=True)
            template.write_text('<p id="host-empty">Host empty state</p>', encoding="utf-8")
            engine = settings.TEMPLATES[0]
            with self.settings(TEMPLATES=[{**engine, "DIRS": [directory, *engine["DIRS"]]}]):
                response = self.client.get(reverse("admin:catalog_tag_changelist"))
        soup = BeautifulSoup(response.content, "html.parser")
        self.assertIsNotNone(soup.select_one("body.nova-list-empty #changelist-form #host-empty"))
        self.assertIsNone(soup.select_one(".nova-workbench-empty"))

    @override_settings(NOVA_ADMIN_LIST_LAYOUT="workspace")
    def test_empty_workbench_omits_stock_counters_and_preserves_sort_on_reset(self):
        self.client.force_login(self.user)
        Tag.objects.create(name="A", slug="first")
        Tag.objects.create(name="B", slug="second")
        url = reverse("admin:catalog_tag_changelist")
        query = {"q": "absent", "slug__exact": "absent", "o": "-2.1", "p": "1", "_facets": ""}
        page = BeautifulSoup(self.client.get(url, query).content, "html.parser")
        self.assertIsNone(page.select_one(".nova-list-count, .paginator, .changelist-footer"))
        href = page.select_one(".nova-workbench-empty a")["href"]
        self.assertEqual(href, "?o=-2.1")
        restored = self.client.get(url + href)
        self.assertEqual(list(restored.context["cl"].result_list.values_list("name", flat=True)), ["B", "A"])
        self.assertContains(restored, 'class="nova-list-count"')
        self.assertContains(restored, 'class="paginator"')

        with patch.object(admin.site.get_model_admin(Tag), "sortable_by", ("name",)):
            for order, reset in (("-2.999.oops.1", "?o=1"), ("0.bad.99", "?")):
                with self.subTest(order=order):
                    page = BeautifulSoup(self.client.get(url, {**query, "o": order}).content, "html.parser")
                    self.assertEqual(page.select_one(".nova-workbench-empty a")["href"], reset)

    @override_settings(NOVA_ADMIN_LIST_LAYOUT="workspace")
    def test_empty_workbench_keeps_host_pagination_and_native_fallbacks(self):
        self.client.force_login(self.user)
        url = reverse("admin:catalog_tag_changelist")
        with TemporaryDirectory() as directory:
            template = Path(directory) / "admin/catalog/tag/pagination.html"
            template.parent.mkdir(parents=True)
            template.write_text('<a href="?o=1">Host ordering</a>', encoding="utf-8")
            engine = settings.TEMPLATES[0]
            with self.settings(TEMPLATES=[{**engine, "DIRS": [directory, *engine["DIRS"]]}]):
                self.assertContains(self.client.get(url), "Host ordering")

        member_url = reverse("admin:catalog_memberprofile_changelist")
        self.assertContains(self.client.get(member_url), 'id="nova-page-size"')
        self.assertContains(self.client.get(url, {"_popup": "1"}), 'class="paginator"')
        with self.settings(NOVA_ADMIN_ENABLED=False):
            self.assertContains(self.client.get(url), 'class="paginator"')
        session = self.client.session
        session[SESSION_KEY] = "native"
        session.save()
        self.assertContains(self.client.get(url), 'class="paginator"')

    @override_settings(NOVA_ADMIN_LIST_LAYOUT="workspace")
    def test_empty_workbench_keeps_an_inherited_third_party_pagination_block(self):
        self.client.force_login(self.user)
        with TemporaryDirectory() as directory:
            template = Path(directory) / "admin/change_list.html"
            template.parent.mkdir()
            template.write_text(
                '{% extends "admin/change_list.html" %}{% block pagination %}'
                '<button type="submit">Custom footer</button>{{ block.super }}{% endblock %}',
                encoding="utf-8",
            )
            engine = settings.TEMPLATES[0]
            template_dirs = [
                Path(apps.get_app_config("nova_admin").path) / "templates",
                directory,
                Path(apps.get_app_config("admin").path) / "templates",
                *engine["DIRS"],
            ]
            with self.settings(TEMPLATES=[{**engine, "DIRS": template_dirs}]):
                response = self.client.get(reverse("admin:catalog_tag_changelist"))
        self.assertContains(response, "Custom footer")
