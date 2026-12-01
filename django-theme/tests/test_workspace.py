from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from bs4 import BeautifulSoup
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.template import Context, Template
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils.safestring import mark_safe

from catalog.models import Product
from nova_admin.preferences import SESSION_KEY


class WorkspaceComponentTests(SimpleTestCase):
    def test_queue_detail_preserves_detail_context_and_current_link(self):
        template = "nova_admin/workspace_queue_detail.html"
        label = mark_safe("<b>申请</b>")
        context = {
            "heading": "待审核", "detail_template": "nova_admin/workspace_details.html",
            "details": [{"label": "已办理", "value": 0}],
            "items": [{"label": label, "current": True, "url": "?page=2&pk=7"},
                      {"label": "只读", "description": label, "url": "//example.com"}],
            "empty_label": "暂无申请",
        }
        soup = BeautifulSoup(render_to_string(template, context), "html.parser")
        self.assertEqual(soup.nav["aria-label"], "待审核")
        self.assertEqual([a["href"] for a in soup.select("nav a")], ["?page=2&pk=7"])
        self.assertEqual(soup.select_one('[aria-current="page"] span').text, label)
        self.assertEqual(soup.small.text, label)
        self.assertEqual(soup.dd.text, "0")
        self.assertFalse(soup.select("b"))
        empty = BeautifulSoup(render_to_string(template, {**context, "items": []}), "html.parser")
        self.assertEqual(empty.nav.p.text, "暂无申请")
        self.assertEqual(empty.dd.text, "0")

    def test_grouped_table_column_counts_links_totals_and_empty_state(self):
        template = "nova_admin/workspace_grouped_table.html"
        label = mark_safe("<b>门店</b>")
        row = {"label": label, "values": [0],
               "links": [{"label": "原单", "url": "?site=2&count=0"},
                         {"label": label, "url": "javascript:void(0)"}]}
        group = {"label": "直营", "rows": [row], "subtotal": {"label": "小计", "values": [0]}}
        context = {"caption": label, "row_heading": "站点", "columns": ["件数"], "groups": [group]}
        simple = BeautifulSoup(render_to_string(template, context), "html.parser")
        self.assertEqual(simple.select_one('[scope="rowgroup"]')["colspan"], "2")
        self.assertFalse(simple.select("tfoot, a, b"))
        self.assertEqual(simple.caption.text, label)
        self.assertEqual(simple.select_one('tbody td').text, "0")
        linked = BeautifulSoup(render_to_string(template, {
            **context, "links_heading": "来源", "total": {"label": "合计", "values": [0]},
        }), "html.parser")
        self.assertEqual(linked.select_one('[scope="rowgroup"]')["colspan"], "3")
        for selector in ("thead tr", "tbody tr:nth-child(2)", "tbody tr:last-child", "tfoot tr"):
            self.assertEqual(len(linked.select_one(selector).find_all(["th", "td"])), 3)
        self.assertEqual([a["href"] for a in linked.select("a")], ["?site=2&count=0"])
        self.assertEqual(linked.tfoot.th.text, "合计")
        self.assertFalse(linked.select("b"))
        self.assertEqual(render_to_string(template).strip(), "")
        self.assertIn("暂无订单", render_to_string(template, {"empty_label": "暂无订单"}))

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

    def test_cursor_pager_works_without_counts_and_omits_unusable_links(self):
        def render(**context):
            html = render_to_string("nova_admin/workspace_pagination.html", context)
            return BeautifulSoup(html, "html.parser")

        pager = render(next_url="?cursor=abc%2B2&status=open")
        self.assertEqual(pager.select_one("a[rel=next]")["href"], "?cursor=abc%2B2&status=open")
        self.assertFalse(pager.select("a[rel=prev], span"))
        self.assertFalse(render(previous_url="//example.com",
                                next_url="javascript:void(0)").select("nav"))

    def test_diff_and_feedback_keep_plain_text_and_zero(self):
        value = mark_safe("<b>test</b>")
        diff = BeautifulSoup(render_to_string("nova_admin/workspace_diff.html", {
            "rows": [{"object": value, "field": value, "before": 1, "after": 0}],
            "errors": [{"object": value, "reason": value}],
            "summary": value,
        }), "html.parser")
        self.assertFalse(diff.select("b"))
        self.assertEqual(len(diff.select("table caption")), 2)
        self.assertEqual(diff.select_one("tbody tr td:last-child").get_text(), "0")
        self.assertFalse(render_to_string("nova_admin/workspace_diff.html").strip())
        feedback = BeautifulSoup(render_to_string("nova_admin/workspace_feedback.html", {
            "heading": value, "message": value, "tone": "danger",
            "action_url": "javascript:void(0)", "action_label": value,
        }), "html.parser")
        self.assertFalse(feedback.select("a, b"))
        self.assertEqual(feedback.select_one('[role="alert"]').get_text(), value)

    @override_settings(USE_THOUSAND_SEPARATOR=True, LANGUAGE_CODE="en")
    def test_progress_distinguishes_unknown_zero_and_determinate_counts(self):
        def render(**counts):
            html = render_to_string("nova_admin/workspace_progress.html", counts)
            return BeautifulSoup(html, "html.parser")

        unknown = render(processed=0)
        self.assertNotIn("value", unknown.progress.attrs)
        self.assertIn("Total unknown", unknown.get_text())
        self.assertNotIn("Failed", unknown.get_text())
        empty = render(total=0, processed=0, failed=0)
        self.assertIsNone(empty.progress)
        self.assertIn("Failed 0", empty.get_text())
        partial = render(total=12345, processed=1100, succeeded=1100)
        self.assertEqual((partial.progress["value"], partial.progress["max"]), ("1100", "12345"))
        self.assertIn("1,100", partial.select_one('[role="status"]').get_text())
        self.assertEqual(render(total=12345, processed=0).progress["value"], "0")

    def test_task_lists_escape_host_text_and_render_optional_empty_states(self):
        text = mark_safe("<b>opaque</b>")
        rows = [{"label": text, "status": text, "tone": "other", "detail": text,
                 "url": "//example.com"}, {"label": "本地", "url": "/admin/", "status": "完成"}]
        html = render_to_string("nova_admin/workspace_item_results.html", {"items": rows})
        result = BeautifulSoup(html, "html.parser")
        self.assertFalse(result.select("b"))
        self.assertEqual([a["href"] for a in result.select("a")], ["/admin/"])
        self.assertEqual(result.select_one("[data-tone]")["data-tone"], "neutral")
        self.assertEqual(result.select_one("td div").text, text)
        history = BeautifulSoup(render_to_string("nova_admin/workspace_history.html", {
            "events": [{"title": text, "actor": text, "detail": text}],
        }), "html.parser")
        self.assertFalse(history.select("b,time"))
        self.assertEqual(history.strong.text, text)
        for template in ("workspace_item_results", "workspace_history"):
            name = f"nova_admin/{template}.html"
            self.assertEqual(render_to_string(name).strip(), "")
            self.assertIn("暂无记录", render_to_string(name, {"empty_label": "暂无记录"}))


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
        lookup = self.parse(self.client.get(self.lookup, {"q": "WORKSPACE", "status": "active", "ignored": "omit"}))
        self.assertEqual(len(lookup.select("h1")), 1)
        self.assertIsNotNone(lookup.select_one(".nova-workspace__filter-tray[open] form[method=get]"))
        initial_lookup = self.parse(self.client.get(self.lookup))
        self.assertIsNotNone(initial_lookup.select_one(".nova-workspace__filter-tray:not([open]) > summary"))
        self.assertEqual(len(lookup.select(".nova-workspace__table tbody tr")), 12)
        self.assertEqual(lookup.select_one('[role="region"]')["tabindex"], "0")
        self.assertEqual(lookup.select_one("tbody .nova-workspace__status")["data-tone"], "success")
        search = lookup.select_one('input[name="q"]')
        self.assertEqual(lookup.select_one(f'label[for="{search["id"]}"]').get_text().rstrip("：:"), "商品名或 SKU")
        next_page = lookup.find("a", string="下一页")["href"]
        state = {"q": ["WORKSPACE"], "status": ["active"], "p": ["2"]}
        self.assertEqual(parse_qs(urlsplit(next_page).query), state)
        second = self.parse(self.client.get(next_page))
        self.assertEqual(len(second.select(".nova-workspace__table tbody tr")), 1)
        self.assertEqual(second.select_one('.nova-workspace__table tbody th[scope="row"]').get_text(), "工作页测试商品 12")
        receipt_link = second.find("a", string="查看回执示例")
        self.assertEqual(urlsplit(receipt_link["href"]).path, self.receipt)
        self.assertEqual(parse_qs(urlsplit(receipt_link["href"]).query), state)
        receipt = self.parse(self.client.get(receipt_link["href"]))
        self.assertIn("DEMO-0001", receipt.select_one("dl").get_text())
        back = receipt.find("a", string="返回商品查询")["href"]
        self.assertEqual(urlsplit(back).path, self.lookup)
        self.assertEqual(parse_qs(urlsplit(back).query), state)
        returned = self.parse(self.client.get(back))
        self.assertEqual(returned.select_one('input[name="q"]')["value"], "WORKSPACE")
        self.assertEqual(returned.select_one('select[name="status"] option[selected]')["value"], "active")
        self.assertIn("第 2 / 2 页", returned.select_one(".nova-workspace__pagination").get_text())
        self.assertFalse(any(soup.select("nav nav.breadcrumbs") for soup in (lookup, receipt)))
        self.assertFalse(receipt.select(".nova-workspace form"))
        self.assertEqual(Product.objects.count(), 14)

    def test_filter_removal_clear_and_invalid_choice(self):
        self.client.force_login(self.viewer)
        page = self.parse(self.client.get(self.lookup, {"q": "WORKSPACE", "status": "active", "p": "2"}))
        chips = page.select(".nova-workspace__applied a")
        self.assertEqual([parse_qs(urlsplit(link["href"]).query) for link in chips],
                         [{"status": ["active"]}, {"q": ["WORKSPACE"]}])
        self.assertEqual(page.find("a", string="清除筛选")["href"], self.lookup)
        draft = self.parse(self.client.get(self.lookup, {"status": "draft"}))
        self.assertEqual([el.text for el in draft.select(".nova-workspace__table tbody th")], ["其他类型"])
        bad = self.parse(self.client.get(self.lookup, {"status": "unknown"}))
        self.assertTrue(bad.select(".errorlist"))
        self.assertFalse(bad.select(".nova-workspace__table, .nova-workspace__empty"))

    @override_settings(ROOT_URLCONF="tests.multisite_urls")
    def test_receipt_modes_keep_site_and_context(self):
        self.client.force_login(self.viewer)
        receipt = reverse("warehouse:catalog_product_workspace_receipt")
        for mode, tone in (("success", "success"), ("partial", "warning"), ("failed", "danger"), ("pending", "info")):
            with self.subTest(mode=mode):
                soup = self.parse(self.client.get(receipt, {"outcome": mode, "q": "A & B", "p": "2",
                                                            "next": "//example.com/"}))
                self.assertEqual(soup.select_one("h2 [data-tone]")["data-tone"], tone)
                back = urlsplit(soup.find("a", string="返回商品查询")["href"])
                self.assertEqual(back.path, reverse("warehouse:catalog_product_workspace"))
                self.assertEqual(parse_qs(back.query), {"q": ["A & B"], "p": ["2"]})
                for link in soup.select('nav[aria-label="示例结果"] a'):
                    self.assertEqual(urlsplit(link["href"]).path, receipt)
                    self.assertEqual(parse_qs(urlsplit(link["href"]).query)["q"], ["A & B"])

    def test_filtered_results_count_only_visible_objects(self):
        self.client.force_login(self.viewer)
        owner = admin.site.get_model_admin(Product)

        def visible(request, obj=None):
            return obj is None or obj.sku.endswith("-00")

        with patch.object(owner, "has_view_or_change_permission", side_effect=visible):
            page = self.parse(self.client.get(self.lookup, {"q": "WORKSPACE", "status": "active"}))
        self.assertEqual(len(page.select(".nova-workspace__table tbody tr")), 1)
        self.assertIn("1 条", page.select_one(".nova-workspace__table caption").text)
        self.assertFalse(page.select(".nova-workspace__pagination"))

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
