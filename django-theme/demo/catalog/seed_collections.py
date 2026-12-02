"""Add product plans once; never restore edited/deleted child records.

ProductCollection IDs 910001 and 910002 are reserved for synthetic plans.
"""
from datetime import date, timedelta

from .models import CollectionStage, ContentNote, MemberProfile, Product, ProductCollection


def seed_collections():
    counts = {"collections": 0, "collection_stages": 0, "content_notes": 0}
    definitions = (
        (910001, "合成示例 · 秋日桌面专题", date(2026, 9, 24), ("KEYBOARD", "ORGANIZER"), "NOVA-DEMO-M001"),
        (910002, "合成示例 · 轻装出行专题", date(2026, 10, 8), ("BACKPACK", "POUCH"), "NOVA-DEMO-M002"),
    )
    for pk, title, starts_on, skus, member_code in definitions:
        products = list(Product.objects.filter(sku__in=["NOVA-DEMO-" + sku for sku in skus]).order_by("pk"))
        owner = MemberProfile.objects.filter(member_code=member_code).first()
        if len(products) != len(skus) or owner is None:
            continue
        collection, created = ProductCollection.objects.get_or_create(pk=pk, defaults={
            "title": title, "starts_on": starts_on, "ends_on": starts_on + timedelta(days=7),
            "featured_product": products[0], "summary": "围绕已有商品安排选品、资料准备与专题核对。仅为本地合成计划。",
        })
        if not created:
            continue
        counts["collections"] += 1
        collection.products.set(products)
        for index, (name, instructions) in enumerate((
            ("核对商品资料", "检查商品名称、规格与配图，并确认专题选品。"),
            ("完成专题复核", "确认主推商品和参与商品一致，记录协作说明。"),
        ), 1):
            CollectionStage.objects.create(collection=collection, title=name, position=index,
                                           owner=owner, due_on=starts_on + timedelta(days=index),
                                           instructions=instructions)
            counts["collection_stages"] += 1
        ContentNote.objects.create(content_object=collection, title="选品范围", body="本专题复用商品目录里的真实合成记录，不触发支付或上架。")
        counts["content_notes"] += 1
    return counts
