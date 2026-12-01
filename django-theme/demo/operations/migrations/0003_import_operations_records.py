from datetime import datetime, time, timedelta
import re

from django.db import migrations
from django.utils import timezone


def audit_time(value, fallback):
    try:
        return timezone.make_aware(datetime.strptime(value, "%Y-%m-%d %H:%M"))
    except (TypeError, ValueError):
        return fallback


def import_records(apps, schema_editor):
    def rows(name):
        return apps.get_model("operations", name).objects.using(schema_editor.connection.alias)

    products = apps.get_model("catalog", "Product")._base_manager.using(schema_editor.connection.alias)
    members = apps.get_model("catalog", "MemberProfile").objects.using(schema_editor.connection.alias)
    now = timezone.now()
    day = timezone.localdate()
    for quote in rows("Quote").exclude(batch__kind="trial").order_by("-batch__created_at", "-pk").select_related("batch").iterator():
        rows("SourceOffer").get_or_create(feed_id=quote.batch.feed_id, product_id=quote.product_id, defaults={
            "amount": quote.amount, "sampled_at": quote.sampled_at, "note": quote.note})

    for order in rows("OrderCase").all():
        matches = list(products.filter(name=order.item).values_list("pk", flat=True)[:2])
        if len(matches) == 1:
            rows("OrderCase").filter(pk=order.pk).update(product_id=matches[0])
        stamp = now
        for clock, detail in order.events:
            try:
                stamp = timezone.make_aware(datetime.combine(day, time.fromisoformat(clock)))
            except (ValueError, TypeError):
                pass
            reference = re.search(r"\b(?:TX|RF|WH)-[A-Za-z0-9-]+\b", detail)
            kind = {"TX": "payment", "RF": "payment", "WH": "stock"}.get(reference[0][:2], "order") if reference else "order"
            rows("OrderEntry").create(order_id=order.pk, kind=kind, detail=detail,
                                      reference=reference[0] if reference else "", recorded_at=stamp)
        for kind, detail in (("payment", order.payment), ("stock", order.inventory)):
            if detail:
                stamp += timedelta(seconds=1)
                rows("OrderEntry").create(order_id=order.pk, kind=kind, detail=detail, recorded_at=stamp)

    for review in rows("Review").all():
        for entry in review.history:
            rows("ReviewDecision").create(review_id=review.pk, operator=entry["who"], result=entry["result"],
                                          note=entry["note"], recorded_at=audit_time(entry.get("time"), now))
        # Match the two original seed customers by stable member code. Unknown legacy
        # evidence stays on the original review until an operator can identify it.
        member_code = {"RV-2001": "NOVA-DEMO-M001", "RV-2002": "NOVA-DEMO-M002"}.get(review.number)
        member = members.filter(member_code=member_code, name=review.member).first()
        if not member or review.open_orders != int(bool(review.order_id)):
            continue
        product_id = rows("OrderCase").filter(pk=review.order_id).values_list("product_id", flat=True).first()
        if review.inventory and not product_id:
            continue
        rows("Review").filter(pk=review.pk).update(customer_id=member.pk)
        rows("MemberAccount").get_or_create(customer_id=member.pk, defaults={"balance": review.balance})
        if review.inventory:
            rows("Holding").create(customer_id=member.pk, product_id=product_id, quantity=review.inventory)
        if review.order_id:
            rows("OrderCase").filter(pk=review.order_id).update(customer_id=member.pk)
    for number, code in (("EX-1002", "NOVA-DEMO-M003"), ("EX-1003", "NOVA-DEMO-M004")):
        member = members.filter(member_code=code).first()
        if member:
            rows("OrderCase").filter(number=number, customer__isnull=True).update(customer_id=member.pk)

    for app in rows("Application").all():
        for entry in app.events:
            rows("ApplicationEvent").create(application_id=app.pk, operator=entry["who"], result=entry["result"],
                                            recorded_at=audit_time(entry.get("time"), now))

    for domain, keys in (("studio.example.test", ("KEYBOARD", "ORGANIZER")), ("forest.example.test", ("BACKPACK", "WALLET"))):
        site = rows("DemoSite").filter(domain=domain).first()
        if site:
            for index, key in enumerate(keys, 1):
                product = products.filter(sku="NOVA-DEMO-" + key).first()
                if product:
                    rows("SiteProduct").create(site_id=site.pk, product_id=product.pk, position=index)


class Migration(migrations.Migration):
    dependencies = [("operations", "0002_relational_operations")]
    operations = [migrations.RunPython(import_records)]
