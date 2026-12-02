"""Request-level budgets on representative synthetic datasets, not production SLAs."""
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from catalog.models import Category, Product


@override_settings(DEBUG=True, NOVA_DEMO_LOOPBACK_ONLY=True)
class DemoQueryBudgetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_scale_demo", products=1000, categories=120, stdout=StringIO())
        cls.user = get_user_model().objects.create_superuser("query-budget", password=None)

    def setUp(self):
        self.client.force_login(self.user)

    def measured(self, url, params, budget):
        # Include authentication, permission navigation, queryset and template work.
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(captured), budget, "\n".join(item["sql"] for item in captured))
        return response, len(captured)

    def test_product_pages_have_bounded_queries_and_rows(self):
        counts = []
        for size in (10, 100):
            response, count = self.measured(reverse("admin:catalog_product_changelist"),
                                            {"q": "NOVA-SCALE", "_nova_page_size": size}, 20)
            self.assertEqual(response.context["cl"].result_count, 1000)
            self.assertEqual(len(response.context["cl"].result_list), size)
            counts.append(count)
        self.assertLessEqual(counts[1], counts[0] + 1, "Page growth must not introduce per-row queries")

    def test_category_tree_has_no_per_node_queries(self):
        self.client.get(reverse("admin:catalog_category_tree"))  # Create its shared revision once.
        response, count = self.measured(reverse("admin:catalog_category_tree"), {}, 12)
        self.assertContains(response, "合成规模分类 0119")
        call_command("seed_scale_demo", products=1000, categories=300, stdout=StringIO())
        larger, larger_count = self.measured(reverse("admin:catalog_category_tree"), {}, 12)
        self.assertContains(larger, "合成规模分类 0299")
        self.assertLessEqual(larger_count, count + 1)

    def test_related_candidates_are_searchable_and_paginated(self):
        response, _ = self.measured(reverse("admin:autocomplete"), {
            "app_label": "catalog", "model_name": "product", "field_name": "category", "term": "合成规模分类",
        }, 8)
        data = response.json()
        self.assertEqual(len(data["results"]), 20)
        self.assertTrue(data["pagination"]["more"])
        exact, _ = self.measured(reverse("admin:autocomplete"), {
            "app_label": "catalog", "model_name": "product", "field_name": "category", "term": "0119",
        }, 8)
        self.assertEqual([item["id"] for item in exact.json()["results"]],
                         [str(Category.objects.get(slug="nova-scale-0119").pk)])

    def test_optional_seed_is_repeatable_and_preserves_edited_and_recycled_rows(self):
        product = Product.objects.get(sku="NOVA-SCALE-00000")
        Product.objects.filter(pk=product.pk).update(stock=9, name="人工修改")
        product.delete()
        category = Category.objects.get(slug="nova-scale-0000")
        category.name = "人工分类"
        category.save(update_fields=["name"])
        call_command("seed_scale_demo", products=1000, categories=120, stdout=StringIO())
        product.refresh_from_db()
        category.refresh_from_db()
        self.assertEqual((product.name, product.stock, category.name), ("人工修改", 9, "人工分类"))
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())
        self.assertEqual(Product.all_objects.count(), 1000)

    def test_seed_limits_and_nonlocal_configuration_reject_before_writes(self):
        for options in ({"products": 10001}, {"categories": 0}):
            with self.assertRaises(CommandError):
                call_command("seed_scale_demo", stdout=StringIO(), **options)
        for config in ({"DEBUG": False}, {"NOVA_DEMO_LOOPBACK_ONLY": False}):
            with override_settings(**config), self.assertRaises(CommandError):
                call_command("seed_scale_demo", stdout=StringIO())
        self.assertEqual(Product.all_objects.count(), 1000)
