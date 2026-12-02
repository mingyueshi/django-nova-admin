"""The analysis sidebar owns both GET forms without moving dashboard filters."""
from urllib.parse import parse_qs, urljoin, urlsplit
from unittest.mock import patch

from bs4 import BeautifulSoup
from django.test import override_settings
from django.urls import reverse

from catalog.models import Category, Product, Tag
from tests.test_product_analysis import ProductAnalysisTestCase


class AnalysisSidebarTests(ProductAnalysisTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.category = Category.objects.create(name="筛选分类", slug="sidebar-category")
        cls.tag = Tag.objects.create(name="筛选标签", slug="sidebar-tag")

    def setUp(self):
        super().setUp()
        self.grant_export()
        self.item = self.product("sidebar-product", self.cutoff)
        Product.objects.filter(pk=self.item.pk).update(category=self.category)
        self.item.tags.add(self.tag)

    def selected_url(self):
        return (self.entry() + f"&chart_category={self.category.pk}&chart_tag={self.tag.pk}"
                "&chart_tag_mode=all&chart_status=draft&chart_start=2026-10-31&chart_end=2026-11-01")

    def test_both_get_forms_are_owned_by_sidebar_and_export_stays_in_results(self):
        url = self.selected_url()
        page = self.open_page(url)
        layout = page.select_one(".product-analysis.nova-workspace__list-layout")
        main = layout.select_one(":scope > .nova-workspace__list-main")
        sidebar = layout.select_one(":scope > details.nova-workspace__panel.nova-workspace__filter-sidebar[open]")
        self.assertEqual(sidebar.summary.get_text(strip=True), "筛选")
        forms = sidebar.select("form")
        self.assertEqual(len(forms), 2)
        chart, tags = forms
        self.assertEqual(chart.get("id"), "product-chart-filters")
        self.assertEqual(tags.find_parent("section")["id"], "product-tag-ranking")
        self.assertEqual([form["method"] for form in forms], ["get", "get"])
        self.assertIsNone(page.select_one("form form"))
        self.assertIsNone(main.select_one('form[method="get"]'))
        self.assertIsNone(sidebar.select_one('form[method="post"]'))
        self.assertEqual(tags["action"], "#product-tag-ranking")
        self.assertEqual(len(page.select("#product-tag-ranking")), 1)
        self.assertIsNotNone(main.select_one("#product-tag-results tbody"))
        self.assertIsNone(main.select_one("#product-tag-results form"))
        for minimum in page.select("#product-tag-ranking input[data-minimum-for]"):
            self.assertIs(minimum.find_parent("form"), tags)
            self.assertIsNotNone(tags.select_one(f'select[name="{minimum["data-minimum-for"]}"]'))
        self.assertEqual(len(page.select("#product-tag-ranking input[data-minimum-for]")), 2)
        window = parse_qs(urlsplit(url).query)["chart_window"][0]
        for form in forms:
            self.assertEqual(form.select_one('[name="chart_window"]')["value"], window)
            self.assertEqual(form.select_one('[name="chart_category"]')["value"], str(self.category.pk))
            self.assertEqual(form.select_one('[name="chart_start"]')["value"], "2026-10-31")
            self.assertEqual(form.select_one('[name="chart_end"]')["value"], "2026-11-01")
        export = main.select_one('#product-details form[method="post"]')
        self.assertIsNotNone(export.select_one('[name="csrfmiddlewaretoken"]'))
        self.assertEqual([field["name"] for field in export.select("[name]")], ["csrfmiddlewaretoken", "_export_csv"])
        self.assertEqual(parse_qs(urlsplit(export["action"]).query), parse_qs(urlsplit(url).query))
        rows = self.csv_rows(self.download(urljoin(url, export["action"])))
        self.assertEqual(rows[1][0], "sidebar-product")
        self.assertIsNotNone(page.select_one('link[href*="nova_admin/workspace.css"]'))

    def test_pagination_keeps_filter_state_and_only_results_change_page(self):
        self.product("second-sidebar-product", self.cutoff).tags.add(self.tag)
        url = self.entry() + f"&chart_tag={self.tag.pk}&chart_tag_mode=any"
        with patch.object(self.owner, "list_per_page", 1):
            first = self.open_page(url)
            target = urljoin(url, first.select_one('#product-details a[rel="next"]')["href"])
            second = self.open_page(target)
        self.assertNotEqual(first.select_one("#product-details tbody a")["href"], second.select_one("#product-details tbody a")["href"])
        self.assertEqual(parse_qs(urlsplit(target).query)["chart_tag"], [str(self.tag.pk)])
        self.assertIsNone(second.select_one('.nova-workspace__filter-sidebar [name="page"]'))
        self.assertEqual(second.select_one('#product-tag-ranking [name="chart_tag"] option[selected]')["value"], str(self.tag.pk))

    def test_invalid_dates_keep_date_form_in_sidebar_and_aria_error_target(self):
        response = self.client.get(self.entry() + "&chart_start=2026-11-02&chart_end=2026-10-31")
        self.assertEqual(response.status_code, 400)
        page = BeautifulSoup(response.content, "html.parser")
        field = page.select_one('.nova-workspace__filter-sidebar #product-analysis-start')
        self.assertEqual(field["aria-invalid"], "true")
        error = page.find(id=field["aria-describedby"])
        self.assertIsNotNone(error)
        self.assertIsNotNone(error.find_parent(class_="nova-workspace__list-main"))
        self.assertIsNone(page.select_one('form[method="post"] [name="_export_csv"]'))

    def test_dashboard_keeps_its_original_filter_and_has_no_analysis_sidebar(self):
        page = self.open_page(reverse("admin:index"))
        chart = page.select_one("#product-chart-filters")
        self.assertIsNotNone(chart)
        self.assertEqual(chart["method"], "get")
        self.assertIsNone(chart.find_parent("details"))
        self.assertIsNone(page.select_one(".nova-workspace__list-layout, .nova-workspace__filter-sidebar, #product-tag-ranking"))
        self.assertIsNone(page.select_one('link[href*="catalog/product-analysis.css"]'))
        self.assertIsNone(page.select_one('[name="chart_start"], [name="chart_end"]'))
        self.assertIsNotNone(chart.find("a", string="联动分析工作台"))

    def test_native_mode_preserves_independent_get_forms_and_export(self):
        url = self.selected_url()
        with override_settings(NOVA_ADMIN_ENABLED=False):
            page = self.open_page(url)
            sidebar = page.select_one("details.product-analysis-filters[open]")
            self.assertEqual(len(sidebar.select('form[method="get"]')), 2)
            self.assertIsNone(page.select_one("form form"))
            self.assertIsNone(page.select_one(".nova-workspace__list-layout, .nova-workspace__filter-sidebar"))
            self.assertIsNone(page.select_one('link[href*="nova_admin/workspace.css"]'))
            export = page.select_one('#product-details form[method="post"]')
            self.assertEqual(self.download(urljoin(url, export["action"])).status_code, 200)
