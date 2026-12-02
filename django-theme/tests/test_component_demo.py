"""Exercise the public demo through Admin's actual permissions and form POSTs."""
import json

from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse


class ComponentDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.reader = users.create_user("components-reader", is_staff=True)
        cls.second = users.create_user("components-second", is_staff=True)
        cls.editor = users.create_user("components-editor", is_staff=True)
        cls.denied = users.create_user("components-denied", is_staff=True)
        view = Permission.objects.get(content_type__app_label="catalog", codename="view_product")
        cls.reader.user_permissions.add(view)
        cls.second.user_permissions.add(view)
        cls.editor.user_permissions.add(Permission.objects.get(content_type__app_label="catalog", codename="change_product"))

    def setUp(self):
        self.client.force_login(self.reader)
        self.url = reverse("admin:catalog_product_components")
        self.payload = {
            "title": "门店补货核对", "item": "2", "quantity": "3", "unit_price": "0.10",
            "password": "secret-component-password", "notes": "请核对批次与送达安排。",
            "priority": "normal", "notify": "on", "delivery_date": "2026-12-03",
            "contact_time": "09:15", "appointment": "2026-12-03T10:30", "action": "preview",
        }

    def session_key(self, site="admin", user=None):
        return f"catalog.components.{site}.{(user or self.reader).pk}"

    def receipt(self, client=None, site="admin", user=None):
        return (client or self.client).session.get(self.session_key(site, user))

    def test_entry_is_in_product_tools_and_native_widgets_are_real(self):
        self.assertNotContains(self.client.get(reverse("admin:index")), self.url)
        self.assertContains(self.client.get(reverse("admin:catalog_product_changelist")), self.url)
        response = self.client.get(self.url)
        soup = BeautifulSoup(response.content, "html.parser")
        form = soup.select_one("form#component-demo-form")
        self.assertEqual(form["method"], "post")
        self.assertEqual(form["enctype"], "multipart/form-data")
        self.assertIn("novalidate", form.attrs)
        self.assertTrue(form.select_one('[name="csrfmiddlewaretoken"]'))
        for field, kind in {
            "title": "text", "quantity": "number", "unit_price": "number", "password": "password",
            "delivery_date": "date", "contact_time": "time", "appointment": "datetime-local",
            "attachment": "file", "notify": "checkbox", "intent": "hidden",
        }.items():
            self.assertEqual(form.select_one(f'[name="{field}"]')["type"], kind)
        self.assertTrue(form.select_one("select#id_item"))
        self.assertTrue(form.select_one("textarea#id_notes"))
        self.assertEqual(len(form.select('[name="priority"][type="radio"]')), 2)
        self.assertIn("required", form.select_one("#id_title").attrs)
        self.assertIn("disabled", form.select_one("#id_warehouse").attrs)
        self.assertIsNone(form.select_one('input[name="protected-processed_by"]'))
        self.assertContains(response, self.reader.username)
        self.assertContains(response, "<strong>演练用途：</strong>", html=True)
        snippet = soup.select_one("details pre code")
        self.assertIn('{% load nova_components %}', snippet.get_text())
        self.assertIn('<form method="post"', snippet.get_text())
        self.assertIsNone(snippet.find("form"))

    def test_button_states_preserve_native_submit_values(self):
        soup = BeautifulSoup(self.client.get(self.url).content, "html.parser")
        for identity, value in (("component-submit", "preview"), ("component-validate", "validate"), ("component-loading", "busy-preview")):
            button = soup.find(id=identity)
            self.assertEqual((button.name, button["type"], button["name"], button["value"]), ("button", "submit", "action", value))
            self.assertNotIn("disabled", button.attrs)
        self.assertEqual(soup.find(id="component-loading")["aria-busy"], "true")
        self.assertIn("disabled", soup.find(id="component-disabled").attrs)
        self.assertNotIn("href", soup.find(id="component-disabled-link").attrs)
        self.assertEqual(soup.find(id="component-reset")["type"], "reset")
        self.assertTrue(soup.find(id="component-icon-only").get("aria-label"))

    def test_permissions_methods_and_login_gate(self):
        self.assertEqual(self.client.put(self.url).status_code, 405)
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.client.force_login(self.denied)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, self.payload).status_code, 403)
        self.client.logout()
        self.assertRedirects(self.client.get(self.url), reverse("admin:login") + "?next=" + self.url)

    def test_csrf_rejected_without_token_and_accepts_real_page_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.reader)
        response = client.get(self.url)
        token = BeautifulSoup(response.content, "html.parser").select_one('[name="csrfmiddlewaretoken"]')["value"]
        self.assertEqual(client.post(self.url, self.payload).status_code, 403)
        self.assertIsNone(self.receipt(client))
        self.assertRedirects(client.post(self.url, {**self.payload, "csrfmiddlewaretoken": token}), self.url + "?receipt=1")

    def test_required_choice_number_and_date_errors_have_associations(self):
        response = self.client.post(self.url, {**self.payload, "title": "", "item": "999", "quantity": "0", "delivery_date": "not-a-date"})
        self.assertEqual(response.status_code, 200)
        for field in ("title", "item", "quantity", "delivery_date"):
            self.assertIn(field, response.context["form"].errors)
            soup = BeautifulSoup(response.content, "html.parser")
            widget = soup.find(id="id_" + field)
            self.assertEqual(widget["aria-invalid"], "true")
            self.assertTrue(any(soup.find(id=reference) is not None and "error" in reference
                                for reference in widget.get("aria-describedby", "").split()))
        self.assertIsNone(self.receipt())
        self.assertContains(response, self.payload["notes"])
        self.assertNotContains(response, self.payload["password"])

    def test_business_rules_are_server_validated(self):
        cases = (
            ({"quantity": "11", "priority": "urgent"}, "__all__", "加急补货每次最多 10 件"),
            ({"quantity": "50", "unit_price": "101.00"}, "__all__", "本次演练预算不能超过"),
            ({"appointment": "2026-12-02T10:30"}, "appointment", "提货预约不得早于"),
        )
        for change, field, message in cases:
            with self.subTest(change=change):
                response = self.client.post(self.url, {**self.payload, **change})
                self.assertIn(field, response.context["form"].errors)
                self.assertContains(response, message)
                self.assertIsNone(self.receipt())

    def test_valid_post_uses_prg_and_only_stores_clean_bounded_data(self):
        payload = {**self.payload, "attachment": SimpleUploadedFile("secret-original-name.txt", b"private uploaded contents", content_type="text/plain")}
        with CaptureQueriesContext(connection) as queries:
            response = self.client.post(self.url, payload, follow=True)
        self.assertEqual(response.redirect_chain, [(self.url + "?receipt=1", 302)])
        receipt = self.receipt()
        self.assertEqual((receipt["item"], receipt["quantity"], receipt["total"]), (2, 3, "0.30"))
        self.assertEqual(receipt["attachment"], {"size": 25, "media_type": "text/plain", "encoding": "UTF-8"})
        self.assertContains(response, 'id="component-demo-receipt"')
        self.assertContains(response, "action / preview")
        for secret in (self.payload["password"], "secret-original-name.txt", "private uploaded contents"):
            self.assertNotContains(response, secret)
            self.assertNotIn(secret, json.dumps(dict(self.client.session)))
        self.assertNotIn("password", receipt)
        writes = [query["sql"] for query in queries if query["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))]
        self.assertTrue(writes)  # A session is written, but no business models are changed.
        self.assertTrue(all('"django_session"' in sql for sql in writes), writes)
        self.assertContains(self.client.get(self.url + "?receipt=1"), self.payload["title"])
        self.assertContains(self.client.get(self.url), 'id="component-demo-form"')

    def test_each_submit_button_reaches_its_actual_action(self):
        for action in ("preview", "validate", "busy-preview"):
            with self.subTest(action=action):
                response = self.client.post(self.url, {**self.payload, "action": action}, follow=True)
                self.assertEqual(self.receipt()["action"], action)
                self.assertContains(response, "action / " + action)

    def test_unknown_or_missing_action_does_not_create_receipt(self):
        for action in ("", "delete-all"):
            with self.subTest(action=action):
                response = self.client.post(self.url, {**self.payload, "action": action})
                self.assertContains(response, "请使用本页提供的提交按钮。")
                self.assertIsNone(self.receipt())

    def test_disabled_and_readonly_fields_ignore_forged_post_values(self):
        response = self.client.post(self.url, {
            **self.payload, "warehouse": "伪造仓库", "intent": "purchase-now",
            "protected-processed_by": "another-admin", "protected-scope": "all-accounts",
        }, follow=True)
        receipt = self.receipt()
        self.assertEqual(receipt["warehouse"], "杭州演示仓")
        self.assertEqual(receipt["intent"], "replenishment-preview-v1")
        self.assertEqual(receipt["processed_by"], self.reader.username)
        self.assertEqual(receipt["scope"], "仅本账号与当前管理站点的会话预览")
        for forged in ("伪造仓库", "purchase-now", "another-admin", "all-accounts"):
            self.assertNotContains(response, forged)

    def test_upload_failures_never_echo_content_password_or_original_name(self):
        for contents, content_type, expected in (
            (b"x" * 8193, "text/plain", "不能超过 8 KiB"),
            (b"<script>private</script>", "text/html", "请选择 UTF-8 纯文本文件"),
            (b"\xff\xfeprivate", "text/plain", "须使用 UTF-8 编码"),
            (b"private\x00binary", "text/plain", "不能包含二进制内容"),
        ):
            with self.subTest(expected=expected):
                upload = SimpleUploadedFile("private-original-filename.txt", contents, content_type=content_type)
                response = self.client.post(self.url, {**self.payload, "attachment": upload})
                self.assertContains(response, expected)
                self.assertNotContains(response, "private-original-filename.txt")
                self.assertNotContains(response, self.payload["password"])
                self.assertIsNone(self.receipt())
                self.assertNotIn("private", json.dumps(dict(self.client.session)))

    def test_valid_upload_on_other_field_error_does_not_leak_or_persist(self):
        response = self.client.post(self.url, {
            **self.payload, "title": "", "attachment": SimpleUploadedFile("sensitive-name.txt", b"sensitive-content", content_type="text/plain"),
        })
        for secret in ("sensitive-name.txt", "sensitive-content", self.payload["password"]):
            self.assertNotContains(response, secret)
            self.assertNotIn(secret, json.dumps(dict(self.client.session)))
        self.assertIsNone(self.receipt())

    def test_invalid_password_is_never_redisplayed(self):
        response = self.client.post(self.url, {**self.payload, "password": "short"})
        self.assertIn("password", response.context["form"].errors)
        password = BeautifulSoup(response.content, "html.parser").find(id="id_password")
        self.assertFalse(password.get("value"))
        self.assertNotContains(response, 'value="short"')
        self.assertIsNone(self.receipt())

    def test_receipt_escapes_user_text_and_invalid_post_keeps_previous_receipt(self):
        self.client.post(self.url, {**self.payload, "title": "<em>补货</em>", "notes": "<script>alert(1)</script>"})
        response = self.client.get(self.url + "?receipt=1")
        self.assertContains(response, "&lt;em&gt;补货&lt;/em&gt;")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")
        previous = self.receipt()
        self.client.post(self.url, {**self.payload, "quantity": "invalid"})
        self.assertEqual(self.receipt(), previous)

    def test_receipt_isolated_by_session_and_authenticated_user(self):
        self.client.post(self.url, self.payload)
        fresh = Client()
        fresh.force_login(self.reader)
        self.assertNotContains(fresh.get(self.url + "?receipt=1"), 'id="component-demo-receipt"')
        other = Client()
        other.force_login(self.second)
        session = other.session
        session[self.session_key()] = self.receipt()  # Even a retained prior user's key cannot leak.
        session.save()
        self.assertNotContains(other.get(self.url + "?receipt=1"), 'id="component-demo-receipt"')
        self.assertIsNone(self.receipt(other, user=self.second))

    @override_settings(ROOT_URLCONF="tests.multisite_urls")
    def test_receipt_and_links_are_scoped_to_admin_site(self):
        self.reader.user_permissions.add(Permission.objects.get(content_type__app_label="catalog", codename="view_category"))
        warehouse = reverse("warehouse:catalog_product_components")
        review = reverse("review:catalog_product_components")
        self.assertRedirects(self.client.post(warehouse, self.payload), warehouse + "?receipt=1")
        self.assertNotContains(self.client.get(review + "?receipt=1"), 'id="component-demo-receipt"')
        self.client.post(review, {**self.payload, "title": "审核站点补货演练"})
        self.assertEqual(self.receipt(site="warehouse")["title"], self.payload["title"])
        self.assertEqual(self.receipt(site="review")["title"], "审核站点补货演练")
        soup = BeautifulSoup(self.client.get(review).content, "html.parser")
        self.assertEqual(soup.select_one("#component-demo-form")["action"], review)
        self.assertTrue(soup.select_one(f'a[href="{reverse("review:catalog_product_changelist")}"]'))
        self.assertTrue(soup.select_one(f'a[href="{reverse("review:index")}"]'))

    @override_settings(NOVA_ADMIN_ENABLED=False)
    def test_native_theme_keeps_working_form_and_receipt(self):
        page = self.client.get(self.url)
        self.assertContains(page, 'id="component-demo-form"')
        self.assertContains(page, 'name="csrfmiddlewaretoken"')
        self.assertRedirects(self.client.post(self.url, self.payload), self.url + "?receipt=1")
        self.assertContains(self.client.get(self.url + "?receipt=1"), "0.30")
