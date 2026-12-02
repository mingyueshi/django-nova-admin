"""Optional, bounded synthetic volume for local admin query/browser checks."""
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction

from catalog.models import Category, Product


class Command(BaseCommand):
    help = "Add synthetic NOVA-SCALE products/categories; preserve existing rows and credentials."

    def add_arguments(self, parser):
        parser.add_argument("--products", type=int, default=1000)
        parser.add_argument("--categories", type=int, default=120)

    def handle(self, *args, **options):
        if not settings.DEBUG or not getattr(settings, "NOVA_DEMO_LOOPBACK_ONLY", False) or connections["default"].vendor != "sqlite":
            raise CommandError("seed_scale_demo requires the local loopback DEBUG=True SQLite demo.")
        products, categories = options["products"], options["categories"]
        if not 1 <= products <= 10000 or not 1 <= categories <= 1000:
            raise CommandError("Use 1..10000 products and 1..1000 categories.")
        with transaction.atomic():
            nodes = []
            added_categories = 0
            for index in range(categories):
                parent = nodes[(index - 1) // 10] if index else None
                node, created = Category.objects.get_or_create(
                    slug=f"nova-scale-{index:04}", defaults={"name": f"合成规模分类 {index:04}", "parent": parent})
                nodes.append(node)
                added_categories += created
            existing = set(Product.all_objects.filter(sku__startswith="NOVA-SCALE-").values_list("sku", flat=True))
            rows = [Product(name=f"合成规模商品 {index:05}", sku=f"NOVA-SCALE-{index:05}",
                            price=Decimal("12.35"), stock=25, category=nodes[index % categories],
                            status=Product.Status.DRAFT, image_key=str(index % 6))
                    for index in range(products) if f"NOVA-SCALE-{index:05}" not in existing]
            Product.objects.bulk_create(rows, batch_size=250)
        self.stdout.write(f"Added products={len(rows)}, categories={added_categories}; existing records preserved.")
