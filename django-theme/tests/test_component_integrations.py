"""Public workspace components must preserve the host pages' submission contracts."""
from io import StringIO
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import Product
from operations.models import (
    BalanceEntry, Batch, DemoSite, PaymentReceipt, PaymentReceiptEvent, Quote,
    Review, SaleOrder, SaleRefund,
)


class ComponentIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with override_settings(DEBUG=True):
            call_command("seed_demo", stdout=StringIO())
        cls.admin = get_user_model().objects.create_superuser("component-integrations")
        cls.review = Review.objects.get(number="RV-2001")
        cls.receipt = PaymentReceipt.objects.get(order__number="RC-1004")
        cls.sale = SaleOrder.objects.get(number="SO-F1001")

    def setUp(self):
        self.client.force_login(self.admin)
        self.review_url = reverse("operations:review", args=[self.review.pk])
        self.prices_url = reverse("operations:prices")
        self.confirm_url = reverse("admin:operations_paymentreceipt_confirm", args=[self.receipt.pk])
        self.refund_url = reverse("admin:operations_saleorder_refund", args=[self.sale.pk])

    def parse(self, response):
        self.assertEqual(response.status_code, 200)
        return BeautifulSoup(response.content, "html.parser")

    def textarea_value(self, element):
        # HTML's textarea parser drops the first newline emitted by Django's widget.
        return element.get_text().removeprefix("\n")

    def financial_form(self, url):
        response = self.client.get(url)
        soup = self.parse(response)
        forms = soup.select('#content-main form[method="post"]')
        self.assertEqual(len(forms), 1)
        return response, soup, forms[0]

    def confirmation_data(self):
        _, _, form = self.financial_form(self.confirm_url)
        return {"channel": self.receipt.channel_id, "amount": "29.00", "evidence_reference": "COMPONENT-PROOF",
                "note": "渠道已核验实收。", "confirmed": "on", "token": form.select_one('[name="token"]')["value"]}

    def test_review_form_keeps_action_csrf_revision_and_field_labels(self):
        soup = self.parse(self.client.get(self.review_url))
        forms = soup.select('.nova-workspace form[method="post"]')
        self.assertEqual(len(forms), 1)
        form = forms[0]
        self.assertEqual(form["action"], self.review_url)
        self.assertEqual(len(form.select('[name="csrfmiddlewaretoken"]')), 1)
        self.assertEqual([item["value"] for item in form.select('input[type="hidden"][name="revision"]')], ["1"])
        self.assertEqual([option["value"] for option in form.select('select[name="decision"] option')], ["followup", "reviewed"])
        self.assertEqual(form.select_one('textarea[name="note"]')["maxlength"], "300")
        self.assertEqual(len(form.select(".nova-form-grid > .nova-workspace__field")), 2)
        for name in ("decision", "note"):
            self.assertIsNotNone(form.select_one(f'label[for="id_{name}"]'))
        submit = form.select_one('button[type="submit"]')
        self.assertEqual(submit.get_text(strip=True), "记录审核结果")
        self.assertIn("nova-workspace__button--primary", submit["class"])

    def test_review_errors_preserve_original_values_and_revision_without_writing(self):
        note = "<em>保留操作人输入</em>"
        response = self.client.post(self.review_url, {"revision": "1", "decision": "reviewed", "note": note})
        soup = self.parse(response)
        form = soup.select_one('.nova-workspace form[method="post"]')
        self.assertEqual(form.select_one('[name="revision"]')["value"], "1")
        self.assertEqual(form.select_one('select[name="decision"] option[selected]')["value"], "reviewed")
        self.assertEqual(self.textarea_value(form.select_one('textarea[name="note"]')), note)
        invalid = form.select_one('#id_decision[aria-invalid="true"]')
        self.assertIsNotNone(invalid)
        self.assertTrue(any("仍有未结事项" in soup.find(id=identifier).get_text()
                            for identifier in invalid.get("aria-describedby", "").split() if soup.find(id=identifier)))
        self.assertFalse(form.select("textarea em"))
        self.review.refresh_from_db()
        self.assertEqual((self.review.revision, self.review.status, self.review.decisions.count()), (1, "pending", 0))
        invalid_form = self.parse(self.client.post(self.review_url, {"revision": "submitted-old-value", "decision": "followup", "note": ""}))
        self.assertEqual(invalid_form.select_one('[name="revision"]')["value"], "submitted-old-value")
        self.assertIsNotNone(invalid_form.select_one('#id_note[aria-invalid="true"]'))

    def test_review_followup_posts_once_and_readonly_user_has_no_write_controls(self):
        data = {"revision": "1", "decision": "followup", "note": "请补充清账凭据。"}
        self.assertRedirects(self.client.post(self.review_url, data), self.review_url)
        self.assertEqual(self.client.post(self.review_url, data).status_code, 409)
        self.review.refresh_from_db()
        self.assertEqual((self.review.revision, self.review.decisions.count()), (2, 1))
        viewer = get_user_model().objects.create_user("component-review-reader", is_staff=True)
        viewer.user_permissions.add(Permission.objects.get(content_type__app_label="operations", codename="view_review"))
        self.client.force_login(viewer)
        soup = self.parse(self.client.get(self.review_url))
        self.assertFalse(soup.select('.nova-workspace form[method="post"]'))
        self.assertNotContains(self.client.get(self.review_url), "核对关联订单")
        self.assertEqual(self.client.post(self.review_url, data).status_code, 403)
        self.client.force_login(self.admin)
        Review.objects.filter(pk=self.review.pk).update(status="reviewed")
        self.assertFalse(self.parse(self.client.get(self.review_url)).select('.nova-workspace form[method="post"]'))

    def test_price_form_submits_domain_and_query_only_then_selects_a_new_product(self):
        site = DemoSite.objects.get(domain="forest.example.test")
        response = self.client.get(self.prices_url, {"q": " NOVA-DEMO ", "site": site.domain, "sku": "NOVA-DEMO-KEYBOARD"})
        soup = self.parse(response)
        form = soup.select_one('form.ops-search[method="get"]')
        self.assertEqual([control["name"] for control in form.select("input[name], select[name], textarea[name]")], ["q", "site"])
        self.assertEqual(form.select_one('input[name="q"]')["type"], "search")
        self.assertEqual(form.select_one('input[name="q"]')["maxlength"], "120")
        self.assertEqual(form.select_one('input[name="q"]')["value"], "NOVA-DEMO")
        self.assertEqual(form.select_one('select[name="site"] option[selected]')["value"], site.domain)
        self.assertFalse(response.context["filter_form"].is_bound)
        self.assertIsNotNone(form.select_one('button[type="submit"].nova-workspace__button'))
        for link in soup.select('.ops-list a[href]'):
            query = parse_qs(urlsplit(link["href"]).query)
            self.assertEqual((query["q"], query["site"]), ([" NOVA-DEMO "], [site.domain]))
            self.assertIn("sku", query)
        self.assertEqual(form.find("a", string="清除筛选")["href"], self.prices_url)
        changed = self.client.get(self.prices_url, {"q": "BACKPACK", "site": site.domain})
        self.assertEqual(changed.context["product"].sku, "NOVA-DEMO-BACKPACK")

    def test_price_form_keeps_query_truncation_escaping_and_404_contracts(self):
        long_query = "  " + "q" * 135 + "  "
        response = self.client.get(self.prices_url, {"q": long_query})
        self.assertEqual(response.context["q"], "q" * 120)
        self.assertEqual(self.parse(response).select_one('input[name="q"]')["value"], "q" * 120)
        payload = '<img src=x onerror="alert(1)">'
        soup = self.parse(self.client.get(self.prices_url, {"q": payload}))
        self.assertEqual(soup.select_one('input[name="q"]')["value"], payload)
        self.assertFalse(soup.select("form.ops-search img"))
        self.assertEqual(self.client.get(self.prices_url, {"site": "not-a-site"}).status_code, 404)
        self.assertEqual(self.client.get(self.prices_url, {"q": "BACKPACK", "sku": "NOVA-DEMO-KEYBOARD"}).status_code, 404)
        self.assertContains(self.client.get(self.prices_url, {"q": "no-sampled-product"}), "没有匹配的采样商品")
        self.assertEqual(self.client.post(self.prices_url, {"q": "BACKPACK"}).status_code, 405)

    def test_price_queries_leave_products_quotes_and_batches_unchanged(self):
        models = (Product, Quote, Batch, DemoSite)
        before = [list(model.objects.order_by("pk").values()) for model in models]
        for params in ({}, {"q": "KEYBOARD"}, {"q": "missing"}, {"site": "forest.example.test"}):
            self.assertEqual(self.client.get(self.prices_url, params).status_code, 200)
        self.assertEqual([list(model.objects.order_by("pk").values()) for model in models], before)

    def test_financial_forms_keep_one_signature_checkbox_csrf_and_cancel_link(self):
        for url, names in ((self.confirm_url, ["channel", "amount", "evidence_reference", "note", "confirmed", "token"]),
                           (self.refund_url, ["reason", "confirmed", "token"])):
            with self.subTest(url=url):
                response, soup, form = self.financial_form(url)
                self.assertEqual(len(soup.select("#content-main")), 1)
                self.assertEqual(len(soup.select('.nova-workspace .nova-workspace__heading h1')), 1)
                self.assertTrue(form.has_attr("novalidate"))
                self.assertNotIn("action", form.attrs)
                self.assertEqual(len(form.select('[name="csrfmiddlewaretoken"]')), 1)
                self.assertEqual(len(soup.select('input[name="token"]')), 1)
                self.assertEqual(form.select_one('[name="token"]')["type"], "hidden")
                self.assertEqual({item["name"] for item in form.select("input[name], select[name], textarea[name]")},
                                 {"csrfmiddlewaretoken", *names})
                checkbox = form.select_one('input[name="confirmed"][type="checkbox"]')
                self.assertFalse(checkbox.has_attr("checked"))
                self.assertTrue(checkbox.has_attr("required"))
                self.assertIsNotNone(form.select_one(f'label[for="{checkbox["id"]}"]'))
                self.assertEqual(form.select_one('button[type="submit"]').get_text(strip=True), response.context["submit_label"])
                cancel = form.find("a", string="取消并返回原单")
                self.assertEqual(cancel["href"], response.context["original_url"])
                self.assertIn("nova-workspace__button", cancel["class"])

    def test_confirmation_field_error_retains_all_posted_values_and_signature(self):
        data = {**self.confirmation_data(), "amount": "28.75", "note": "<b>保留原输入</b>", "evidence_reference": "FAILED-PROOF"}
        before = PaymentReceiptEvent.objects.count(), BalanceEntry.objects.count()
        response = self.client.post(self.confirm_url, data)
        soup = self.parse(response)
        form = soup.select_one('#content-main form[method="post"]')
        self.assertEqual(form.select_one('#id_amount')["value"], "28.75")
        self.assertEqual(form.select_one('#id_evidence_reference')["value"], "FAILED-PROOF")
        self.assertEqual(self.textarea_value(form.select_one('#id_note')), data["note"])
        self.assertEqual(form.select_one('[name="token"]')["value"], data["token"])
        self.assertTrue(form.select_one('#id_confirmed').has_attr("checked"))
        invalid = form.select_one('#id_amount[aria-invalid="true"]')
        self.assertIsNotNone(invalid)
        self.assertTrue(any("应收金额不符" in soup.find(id=identifier).get_text()
                            for identifier in invalid.get("aria-describedby", "").split() if soup.find(id=identifier)))
        self.assertEqual((PaymentReceiptEvent.objects.count(), BalanceEntry.objects.count()), before)

    def test_confirmation_non_field_error_and_terminal_state_remain_visible(self):
        data = self.confirmation_data()
        forged = self.parse(self.client.post(self.confirm_url, {**data, "token": "original-forged-token"}))
        self.assertEqual(forged.select_one('[name="token"]')["value"], "original-forged-token")
        self.assertEqual(forged.get_text().count("确认页已过期或不完整，请返回原单重新打开。"), 1)
        self.assertEqual(self.client.post(self.confirm_url, data).status_code, 302)
        replay = self.client.post(self.confirm_url, data)
        soup = self.parse(replay)
        self.assertFalse(soup.select('#content-main form[method="post"]'))
        self.assertFalse(soup.select('#content-main button[type="submit"]'))
        self.assertEqual(soup.get_text().count("记录已更新，确认内容不再适用，请返回原单重新核对。"), 1)
        self.assertContains(replay, "当前状态不能再执行此操作")
        self.assertEqual(soup.find("a", string="返回原单")["href"], reverse("admin:operations_paymentreceipt_change", args=[self.receipt.pk]))

    def test_refund_form_can_recover_from_required_error_and_credit_only_once(self):
        response, _, form = self.financial_form(self.refund_url)
        token = form.select_one('[name="token"]')["value"]
        data = {"token": token, "reason": "组件迁移后的整单退款。"}
        error = self.parse(self.client.post(self.refund_url, data))
        self.assertIsNotNone(error.select_one('#id_confirmed[aria-invalid="true"]'))
        self.assertEqual(self.textarea_value(error.select_one('#id_reason')), data["reason"])
        self.assertEqual(error.select_one('[name="token"]')["value"], token)
        self.assertEqual(self.client.post(self.refund_url, {**data, "confirmed": "on"}).status_code, 302)
        self.sale.refresh_from_db()
        self.assertEqual(self.sale.state, SaleOrder.State.REFUNDED)
        self.assertEqual(SaleRefund.objects.filter(order=self.sale).count(), 1)
        closed = self.parse(self.client.get(self.refund_url))
        self.assertFalse(closed.select('#content-main form[method="post"]'))
        self.assertEqual(closed.find("a", string="返回原单")["href"], response.context["original_url"])

    def test_native_fallback_preserves_form_controls_and_does_not_add_runtime(self):
        with override_settings(NOVA_ADMIN_ENABLED=False):
            for url in (self.review_url, self.confirm_url, self.refund_url, self.prices_url):
                with self.subTest(url=url):
                    soup = self.parse(self.client.get(url))
                    self.assertFalse(soup.select('script[src*="components"]'))
                    self.assertFalse(soup.select('link[href*="workspace.css"]'))
                    self.assertIsNotNone(soup.select_one('.nova-workspace button[type="submit"]'))
            self.assertEqual(self.client.post(self.confirm_url, self.confirmation_data()).status_code, 302)

    def test_studio_budget_fields_preserve_formset_names_and_javascript_hooks(self):
        url = reverse("admin:catalog_product_studio_budget")
        soup = self.parse(self.client.get(url))
        form = soup.select_one('form[data-studio-budget][method="post"]')
        self.assertEqual(len(form.select('input[name="cost-TOTAL_FORMS"]')), 1)
        self.assertEqual(len(form.select('[name="csrfmiddlewaretoken"]')), 1)
        row = form.select_one('[data-cost-line]')
        self.assertEqual([field["name"] for field in row.select('.nova-workspace__field input')],
                         ["cost-0-item", "cost-0-quantity", "cost-0-price"])
        self.assertIsNotNone(row.select_one('input[name="cost-0-DELETE"]'))
        self.assertIsNotNone(row.select_one('button[data-remove-line][type="button"]'))
        self.assertIsNotNone(form.select_one('button[data-add-line][type="button"]'))
        self.assertEqual(form.select_one('button[type="submit"]').get_text(strip=True), "保存费用预算")
