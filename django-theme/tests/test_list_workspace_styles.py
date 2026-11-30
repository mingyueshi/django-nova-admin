from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.models import Product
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
