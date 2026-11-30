from unittest.mock import patch

from bs4 import BeautifulSoup
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse

from catalog.models import Product, ProductReviewEntry


class ProductChecklistTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.viewer = user_model.objects.create_user("checklist-viewer", is_staff=True)
        cls.viewer.user_permissions.add(Permission.objects.get(content_type__app_label="catalog", codename="view_product"))
        cls.products = [Product.objects.create(name=f"样品 {n}", sku=f"LIST-{n}", price="12.34") for n in range(7)]
        cls.url = reverse("admin:catalog_product_checklist")

    def setUp(self):
        self.client.force_login(self.viewer)

    def preview(self, ids, action="done", query=""):
        return self.client.post(self.url + query, {"selected": ids, "action": action})

    def apply(self, preview):
        return self.client.post(self.url, {"stage": "apply", "token": preview.context["token"]})

    def test_id_search_and_page_selection(self):
        pk = self.products[0].pk
        for query in [str(pk), f"#{pk}", "LIST-0"]:
            page = self.client.get(self.url, {"q": query}).context["page"]
            self.assertEqual([p.pk for p in page], [pk])
        response = self.client.get(reverse("admin:catalog_product_changelist"), {"q": f"#{pk}"})
        soup = BeautifulSoup(response.content, "html.parser")
        self.assertEqual([cell.text.strip() for cell in soup.select(".field-id")], [str(pk)])
        lookup = self.client.get(reverse("admin:catalog_product_workspace"), {"q": f"#{pk}"})
        self.assertEqual([obj.pk for obj in lookup.context["page"]], [pk])
        second = self.client.get(self.url, {"p": 2, "picked": f"{pk},{self.products[-1].pk}"})
        self.assertEqual(second.context["off_page"], [pk])
        self.assertEqual(second.context["selected_count"], 2)
        self.assertEqual(second.context["items"][-1]["selected"], True)

    def test_confirm_return_receipt_and_replay_after_opposite_action(self):
        ids = [self.products[0].pk, self.products[-1].pk]
        preview = self.preview(ids, query="?q=LIST&state=todo&p=2")
        self.assertContains(preview, "返回调整选择")
        self.assertFalse(ProductReviewEntry.objects.exists())
        response = self.apply(preview)
        self.assertEqual(response.status_code, 302)
        receipt = self.client.get(response.url)
        self.assertEqual([row.product_id for row in receipt.context["rows"]], ids)
        self.assertContains(receipt, "state=todo")
        self.assertEqual(self.client.get(self.url, {"state": "done"}).context["page"].paginator.count, 2)
        undo = self.apply(self.preview(ids, "todo"))
        self.assertEqual(undo.status_code, 302)
        self.assertEqual(self.apply(preview).url, response.url)
        self.assertEqual(ProductReviewEntry.objects.count(), 4)
        self.assertEqual(self.client.get(self.url, {"state": "done"}).context["page"].paginator.count, 0)
        self.assertEqual(self.client.get(response.url).context["rows"][0].reviewed, True)

    def test_session_isolation_permissions_and_csrf(self):
        pk = self.products[0].pk
        preview = self.preview([pk])
        receipt_url = self.apply(preview).url
        other = Client()
        other.force_login(self.viewer)
        self.assertEqual(other.get(receipt_url).status_code, 404)
        self.assertContains(other.post(self.url, {"stage": "apply", "token": preview.context["token"]}), "确认单已失效")
        self.assertEqual(other.get(self.url, {"state": "done"}).context["page"].paginator.count, 0)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.viewer)
        self.assertEqual(csrf.post(self.url, {"selected": [pk], "action": "done"}).status_code, 403)
        self.viewer.user_permissions.clear()
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.get(receipt_url).status_code, 403)

    def test_entire_batch_revalidated_and_malformed_input_has_no_effect(self):
        ids = [p.pk for p in self.products[:2]]
        self.assertContains(self.preview([]), "请先勾选")
        self.assertContains(self.preview(["bad"]), "商品 ID 无效")
        self.assertContains(self.preview(ids, "unlisted"), "有效的批量操作")
        self.assertContains(self.preview([ids[0], 99999]), "请重新选择")
        self.assertContains(self.preview(ids, query=f"?q=%23{ids[0]}"), "请重新选择")
        preview = self.preview(ids)
        owner = admin.site.get_model_admin(Product)
        with patch.object(owner, "get_queryset", return_value=Product.objects.filter(pk=ids[0])):
            self.assertContains(self.apply(preview), "本批未执行")
        self.assertFalse(ProductReviewEntry.objects.exists())
