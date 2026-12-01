from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse


class FormStudioTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.reader = get_user_model().objects.create_user("studio-reader", is_staff=True)
        cls.reader.user_permissions.add(Permission.objects.get(content_type__app_label="catalog", codename="view_product"))
        cls.other = get_user_model().objects.create_user("other-staff", is_staff=True)

    def setUp(self):
        self.client.force_login(self.reader)
        self.urls = {page: reverse(f"admin:catalog_product_studio_{page}") for page in ("draft", "budget", "preview")}
        self.draft = {"title": "周末陈列", "description": "本周精选", "sample": "4", "channels": ["store", "member"],
                      "start": "2026-12-01", "end": "2026-12-03"}

    def test_links_permissions_and_methods(self):
        listing = reverse("admin:catalog_product_changelist")
        self.assertNotContains(self.client.get(reverse("admin:index")), self.urls["draft"])
        self.assertContains(self.client.get(listing), self.urls["draft"])
        self.assertEqual(self.client.post(self.urls["preview"]).status_code, 405)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.reader)
        self.assertEqual(csrf_client.post(self.urls["draft"], self.draft).status_code, 403)
        self.client.force_login(self.other)
        for url in self.urls.values():
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.get(listing).status_code, 403)
        self.client.logout()
        self.assertRedirects(self.client.get(self.urls["draft"]), reverse("admin:login") + "?next=" + self.urls["draft"])

    def test_draft_errors_save_reload_and_isolation(self):
        response = self.client.post(self.urls["draft"], {**self.draft, "end": "2026-11-30"})
        self.assertFormError(response.context["form"], "end", "结束日期须等于或晚于开始日期。")
        soup = BeautifulSoup(response.content, "html.parser")
        invalid = soup.select_one('input[name="end"][aria-invalid="true"]')
        self.assertIsNotNone(invalid)
        self.assertTrue(any(
            (message := soup.find(id=identifier)) is not None
            and "结束日期须等于或晚于开始日期。" in message.get_text()
            for identifier in invalid.get("aria-describedby", "").split()
        ))
        self.assertContains(response, self.draft["title"])
        self.assertNotContains(self.client.get(self.urls["preview"]), self.draft["title"])
        self.assertRedirects(self.client.post(self.urls["draft"], self.draft), self.urls["preview"])
        proof = self.client.get(self.urls["preview"])
        for value in ("周末陈列", "门店展台、会员专区", "Orbit 折叠支架", "2026-12-03", "会话草稿"):
            self.assertContains(proof, value)
        self.assertEqual(self.client.get(self.urls["draft"]).context["form"]["title"].value(), self.draft["title"])
        fresh = Client()
        fresh.force_login(self.reader)
        self.assertNotContains(fresh.get(self.urls["preview"]), self.draft["title"])

    def test_decimal_formset_removal_partial_input_and_empty_budget(self):
        data = {"cost-TOTAL_FORMS": "3", "cost-INITIAL_FORMS": "2",
                "cost-0-item": "台卡", "cost-0-quantity": "3", "cost-0-price": "0.10",
                "cost-1-DELETE": "on", "cost-2-item": "赠送样品", "cost-2-quantity": "1", "cost-2-price": "0.00"}
        self.assertRedirects(self.client.post(self.urls["budget"], data), self.urls["preview"])
        proof = self.client.get(self.urls["preview"])
        self.assertEqual(str(proof.context["total"]), "0.30")
        self.assertEqual(len(proof.context["costs"]), 2)
        self.assertNotContains(proof, "商品摄影")
        error = self.client.post(self.urls["budget"], {**data, "cost-0-quantity": "0"})
        self.assertIn("quantity", error.context["lines"].forms[0].errors)
        empty = self.client.post(self.urls["budget"], {**data, "cost-0-DELETE": "on", "cost-2-DELETE": "on"})
        self.assertTrue(empty.context["lines"].non_form_errors())
        self.assertEqual(str(self.client.get(self.urls["preview"]).context["total"]), "0.30")
        self.assertRedirects(self.client.post(self.urls["draft"], self.draft), self.urls["preview"])
        self.assertEqual(str(self.client.get(self.urls["preview"]).context["total"]), "0.30")

    def test_markup_native_fallback_and_current_navigation(self):
        from django.test import override_settings
        with override_settings(NOVA_ADMIN_ENABLED=False):
            soup = BeautifulSoup(self.client.get(self.urls["draft"]).content, "html.parser")
        self.assertTrue(soup.select_one('input[name="csrfmiddlewaretoken"]'))
        self.assertFalse(soup.select('script[src*="form-studio.js"]'))
        nav = soup.select_one("nav.nova-section-nav[aria-label]")
        self.assertIsNotNone(nav)
        self.assertEqual({link["href"] for link in nav.select("a[href]")}, set(self.urls.values()))
        self.assertEqual([link["href"] for link in nav.select('a[aria-current="page"]')], [self.urls["draft"]])
        proof = self.client.post(self.urls["draft"], {**self.draft, "title": "<em>样品</em>"}, follow=True)
        self.assertContains(proof, "&lt;em&gt;样品&lt;/em&gt;")
