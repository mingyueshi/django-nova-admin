"""Date navigation remains Django's navigation when presented as a sidebar."""
from contextlib import nullcontext
from copy import deepcopy
from datetime import date, datetime, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils.translation import gettext

from catalog.models import Product, ProductCollection
from nova_admin.preferences import SESSION_KEY


class DateHierarchySidebarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser("date-sidebar-admin", password=None)
        cls.staff = get_user_model().objects.create_user("date-sidebar-staff", is_staff=True, password=None)
        cls.old_product = Product.objects.create(name="旧主推商品", sku="DATE-SIDEBAR-OLD", price="10.00")
        cls.new_product = Product.objects.create(name="新主推商品", sku="DATE-SIDEBAR-NEW", price="20.00")
        Product.objects.filter(pk=cls.old_product.pk).update(updated_at=datetime(2025, 7, 1, 12, tzinfo=timezone.utc))
        Product.objects.filter(pk=cls.new_product.pk).update(updated_at=datetime(2026, 8, 11, 12, tzinfo=timezone.utc))
        cls.previous = ProductCollection.objects.create(
            title="日期回归 去年", starts_on=date(2025, 12, 15), ends_on=date(2026, 1, 20), featured_product=cls.old_product,
        )
        cls.january = ProductCollection.objects.create(
            title="日期回归 一月", starts_on=date(2026, 1, 4), ends_on=date(2026, 2, 2), featured_product=cls.new_product,
        )
        cls.march_first = ProductCollection.objects.create(
            title="日期回归 三月上旬", starts_on=date(2026, 3, 5), ends_on=date(2026, 4, 6), featured_product=cls.new_product,
        )
        cls.march_last = ProductCollection.objects.create(
            title="日期回归 三月下旬", starts_on=date(2026, 3, 9), ends_on=date(2026, 5, 10), featured_product=cls.new_product,
        )
        ProductCollection.objects.create(title="搜索范围外", starts_on=date(2027, 6, 1), ends_on=date(2027, 6, 30))

    def setUp(self):
        self.client.force_login(self.user)
        self.owner = admin.site.get_model_admin(ProductCollection)
        self.url = reverse("admin:catalog_productcollection_changelist")
        self.query = {"q": "日期回归", "o": "1"}
        self.set_mode("light")

    def set_mode(self, mode):
        session = self.client.session
        session[SESSION_KEY] = mode
        session.save()

    def page(self, query=None, *, url=None, client=None):
        response = (client or self.client).get(url or self.url, self.query if query is None else query)
        self.assertEqual(response.status_code, 200)
        return response, BeautifulSoup(response.content, "html.parser")

    def date_section(self, page, label="开始日期", *, field="starts_on"):
        panels = page.select("section.nova-date-hierarchy[data-nova-date-hierarchy]")
        self.assertEqual(len(panels), 1)
        section = panels[0]
        heading = section.select_one("h3#nova-date-hierarchy-heading")
        self.assertEqual(heading.get_text(strip=True), label)
        self.assertTrue(heading.has_attr("hidden"))
        self.assertEqual(section["data-nova-date-field"], field)
        summary = gettext(" By %(filter_title)s ") % {"filter_title": label}
        self.assertEqual(section["data-nova-date-summary"].strip(), summary.strip())
        self.assertIsNone(section.find_parent("form"))
        self.assertIsNone(section.select_one("form, input, select, textarea, button"))
        return section

    def link(self, page, expected):
        params = {key: [str(value)] for key, value in expected.items()}
        for link in page.select(".toplinks a[href]"):
            target = urljoin(self.url, link["href"])
            self.assertEqual(urlsplit(target).path, self.url)
            if parse_qs(urlsplit(target).query) == params:
                return target
        self.fail(f"Missing native date hierarchy link for {params}")

    def assert_records(self, response, records):
        self.assertCountEqual(list(response.context["cl"].queryset), records)

    def host_date_template(self, source):
        templates = deepcopy(settings.TEMPLATES)
        templates[0]["APP_DIRS"] = False
        templates[0]["OPTIONS"]["loaders"] = [
            ("django.template.loaders.locmem.Loader", {"admin/catalog/productcollection/date_hierarchy.html": source}),
            "django.template.loaders.filesystem.Loader",
            "django.template.loaders.app_directories.Loader",
        ]
        return override_settings(TEMPLATES=templates)

    def test_year_month_day_and_back_links_preserve_query_sort_and_records(self):
        response, page = self.page()
        self.date_section(page)
        self.assert_records(response, [self.previous, self.january, self.march_first, self.march_last])
        year = {**self.query, "starts_on__year": "2026"}
        response, page = self.page({}, url=self.link(page, year))
        self.assert_records(response, [self.january, self.march_first, self.march_last])
        month = {**year, "starts_on__month": "3"}
        response, page = self.page({}, url=self.link(page, month))
        self.assert_records(response, [self.march_first, self.march_last])
        day = {**month, "starts_on__day": "9"}
        response, page = self.page({}, url=self.link(page, day))
        self.assert_records(response, [self.march_last])
        for expected, records in (
            (month, [self.march_first, self.march_last]),
            (year, [self.january, self.march_first, self.march_last]),
            (self.query, [self.previous, self.january, self.march_first, self.march_last]),
        ):
            back = page.select_one(".toplinks a.date-back, .toplinks .date-back a")
            self.assertIsNotNone(back)
            self.assertEqual(parse_qs(urlsplit(back["href"]).query), {key: [value] for key, value in expected.items()})
            response, page = self.page({}, url=urljoin(self.url, back["href"]))
            self.assert_records(response, records)
            self.date_section(page)

    def test_alternate_date_field_uses_metadata_label_and_its_own_lookups(self):
        field = ProductCollection._meta.get_field("ends_on")
        with patch.object(self.owner, "date_hierarchy", "ends_on"), patch.object(field, "verbose_name", "专题截止日期"):
            query = {**self.query, "ends_on__year": "2026", "ends_on__month": "4"}
            response, page = self.page(query)
            self.date_section(page, str(field.verbose_name), field="ends_on")
            self.assert_records(response, [self.march_first])
            target = self.link(page, {**query, "ends_on__day": "6"})
            self.assertNotIn("starts_on__", target)
            response, _ = self.page({}, url=target)
            self.assert_records(response, [self.march_first])

    @override_settings(TIME_ZONE="Asia/Shanghai")
    def test_related_date_field_uses_terminal_metadata_and_native_navigation(self):
        path = "featured_product__updated_at"
        with patch.object(self.owner, "date_hierarchy", path):
            _, page = self.page()
            self.date_section(page, str(Product._meta.get_field("updated_at").verbose_name), field=path)
            year = {**self.query, path + "__year": "2026"}
            response, page = self.page({}, url=self.link(page, year))
            self.assert_records(response, [self.january, self.march_first, self.march_last])
            month = {**year, path + "__month": "8"}
            response, page = self.page({}, url=self.link(page, month))
            day = {**month, path + "__day": "11"}
            response, page = self.page({}, url=self.link(page, day))
            self.assert_records(response, [self.january, self.march_first, self.march_last])
            back = page.select_one(".toplinks a.date-back, .toplinks .date-back a")
            self.assertEqual(parse_qs(urlsplit(back["href"]).query),
                             {key: [value] for key, value in month.items()})

    def test_wrapper_keeps_native_navigation_markup_in_default_and_workspace_layouts(self):
        query = {**self.query, "starts_on__year": "2026", "starts_on__month": "3"}
        for layout in ("default", "workspace"):
            with self.subTest(layout=layout), override_settings(NOVA_ADMIN_LIST_LAYOUT=layout):
                self.set_mode("light")
                _, themed = self.page(query)
                section = self.date_section(themed)
                self.set_mode("native")
                _, native = self.page(query)
                self.assertIsNone(native.select_one("[data-nova-date-hierarchy]"))
                self.assertEqual(str(section.select_one(".toplinks")), str(native.select_one(".toplinks")))

    def test_theme_off_native_and_popup_leave_original_date_navigation(self):
        for fallback in ("theme-off", "native", "popup"):
            with self.subTest(fallback=fallback):
                self.set_mode("native" if fallback == "native" else "light")
                query = {**self.query, **({"_popup": "1"} if fallback == "popup" else {})}
                settings = override_settings(NOVA_ADMIN_ENABLED=False) if fallback == "theme-off" else nullcontext()
                with settings:
                    _, page = self.page(query)
                self.assertIsNone(page.select_one("[data-nova-date-hierarchy], #nova-date-hierarchy-heading"))
                self.assertIsNotNone(page.select_one(".toplinks a[href]"))
                self.link(page, {**query, "starts_on__year": "2026"})

    def test_list_filter_and_editable_post_keep_single_filter_form_ownership_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        query = {**self.query, "starts_on__year": "2026", "starts_on__month": "3", "starts_on__day": "9"}
        with patch.object(self.owner, "list_filter", ["ends_on"]), patch.object(self.owner, "list_editable", ("ends_on",)):
            response, page = self.page(query, client=client)
            self.assert_records(response, [self.march_last])
            self.date_section(page)
            self.assertEqual(len(page.select("#changelist-filter")), 1)
            self.assertEqual(len(page.select('#changelist-filter details[data-filter-title]')), 1)
            self.assertIsNone(page.select_one("form form"))
            form = page.select_one("form#changelist-form")
            self.assertEqual(form["method"], "post")
            token = form.select_one('[name="csrfmiddlewaretoken"]')["value"]
            for name in ("csrfmiddlewaretoken", "form-TOTAL_FORMS", "form-INITIAL_FORMS", "form-0-id", "form-0-ends_on", "_selected_action"):
                self.assertIs(form.select_one(f'[name="{name}"]').find_parent("form"), form)
            search = page.select_one("#changelist-search")
            self.assertEqual(search["method"], "get")
            self.assertIsNone(search.select_one('[name="csrfmiddlewaretoken"], [name^="form-"]'))
            payload = {
                "form-TOTAL_FORMS": "1", "form-INITIAL_FORMS": "1", "form-MIN_NUM_FORMS": "0",
                "form-MAX_NUM_FORMS": "1000", "form-0-id": str(self.march_last.pk),
                "form-0-ends_on": "2026-05-12", "_save": "Save",
            }
            target = response.wsgi_request.get_full_path()
            self.assertEqual(client.post(target, payload).status_code, 403)
            self.march_last.refresh_from_db()
            self.assertEqual(self.march_last.ends_on, date(2026, 5, 10))
            self.assertEqual(client.post(target, {**payload, "csrfmiddlewaretoken": token}).status_code, 302)
            self.march_last.refresh_from_db()
            self.assertEqual(self.march_last.ends_on, date(2026, 5, 12))

    def test_model_without_date_hierarchy_has_no_wrapper_or_date_navigation(self):
        url = reverse("admin:catalog_product_changelist")
        self.assertIsNone(admin.site.get_model_admin(Product).date_hierarchy)
        _, page = self.page({}, url=url)
        self.assertIsNone(page.select_one("[data-nova-date-hierarchy], #nova-date-hierarchy-heading, .toplinks"))

    def test_empty_root_has_no_invented_date_choices(self):
        response, page = self.page({"q": "不存在的专题", "o": "1"})
        self.assertEqual(response.context["cl"].result_count, 0)
        self.assertIsNone(page.select_one(".toplinks a[href]"))
        # SSR may retain the native empty date block; presentation can suppress it.
        self.assertLessEqual(len(page.select("[data-nova-date-hierarchy]")), 1)
        self.assertIsNone(page.select_one("form form"))

    def test_empty_dated_result_retains_working_parent_navigation(self):
        query = {**self.query, "starts_on__year": "2026", "starts_on__month": "8"}
        response, page = self.page(query)
        self.assertEqual(response.context["cl"].result_count, 0)
        self.date_section(page)
        parent = self.link(page, {**self.query, "starts_on__year": "2026"})
        response, page = self.page({}, url=parent)
        self.assert_records(response, [self.january, self.march_first, self.march_last])

    def test_host_message_survives_empty_native_date_navigation(self):
        with self.host_date_template('<p id="host-date-message">没有日期时仍须展示的宿主说明</p>'):
            response, page = self.page({"q": "不存在的专题"})
        self.assertEqual(response.context["cl"].result_count, 0)
        section = page.select_one("[data-nova-date-hierarchy]")
        self.assertEqual(section.select_one("#host-date-message").get_text(), "没有日期时仍须展示的宿主说明")
        self.assertFalse(section.has_attr("hidden"))
        self.assertIsNone(section.find_parent(attrs={"hidden": True}))
        self.assertIsNone(section.select_one(".toplinks a[href]"))

    def test_host_date_template_form_keeps_its_own_csrf_and_control_ownership(self):
        source = '''{% extends "admin/date_hierarchy.html" %}
            {% block date-hierarchy-toplinks %}{{ block.super }}
              <p id="host-date-message">宿主日期工具</p>
              <form id="host-date-form" method="post" action="/host-date-preview/">
                {% csrf_token %}<input name="host_scope" value="date-preview">
                <button type="submit" name="host_action" value="preview">预览</button>
              </form>
            {% endblock %}'''
        with self.host_date_template(source):
            _, page = self.page()
        section = page.select_one("[data-nova-date-hierarchy]")
        self.assertFalse(section.has_attr("hidden"))
        self.assertIsNone(section.find_parent("form"))
        self.assertIsNotNone(section.select_one(".toplinks a[href]"))
        self.assertEqual(section.select_one("#host-date-message").get_text(), "宿主日期工具")
        form = section.select_one("#host-date-form")
        self.assertEqual((form["method"], form["action"]), ("post", "/host-date-preview/"))
        self.assertTrue(form.select_one('[name="csrfmiddlewaretoken"]')["value"])
        for control in form.select("input, button"):
            self.assertIs(control.find_parent("form"), form)
        business = page.select_one("#changelist-form")
        self.assertIsNotNone(business.select_one('[name="csrfmiddlewaretoken"]'))
        self.assertIsNone(business.select_one('[name="host_scope"], [name="host_action"]'))
        self.assertIsNone(page.select_one("form form"))

    def test_model_permission_still_controls_access_to_date_navigation(self):
        self.client.force_login(self.staff)
        denied = self.client.get(self.url)
        self.assertEqual(denied.status_code, 403)
        self.assertNotContains(denied, "data-nova-date-hierarchy", status_code=403)
        self.staff.user_permissions.add(Permission.objects.get(content_type__app_label="catalog", codename="view_productcollection"))
        _, page = self.page()
        self.date_section(page)
        self.assertIsNone(page.select_one('[name="_save"], [name="_selected_action"]'))
