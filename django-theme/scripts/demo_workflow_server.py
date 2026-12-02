#!/usr/bin/env python3
"""Run real Admin workflows against fresh, synthetic in-memory data only.

Fixture session cookies are written to --manifest for browser tests. Accounts
have no usable passwords. The server binds to loopback, never loads a demo DB,
and disappears with all its data when stopped. Do not deploy this test harness.
"""
import argparse
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
import json
from pathlib import Path
from threading import Lock

from export_admin_samples import configure_django


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=4197)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--with-roles", action="store_true", help="Also create the three workflow roles after their migrations.")
    parser.add_argument("--compact", action="store_true", help="Render this isolated host using its existing compact-density setting.")
    options = parser.parse_args()
    configure_django()
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.staticfiles.handlers import StaticFilesHandler
    from django.core.management import call_command
    from django.core.servers.basehttp import ThreadedWSGIServer, WSGIRequestHandler
    from django.core.wsgi import get_wsgi_application
    from django.db import connections
    from django.http import HttpResponseNotAllowed, JsonResponse
    from django.test import Client
    from django.urls import path
    from django.utils import timezone
    from catalog.models import Category, MemberProfile, Product, ProductCollection, ProductRecycleEntry
    from operations.models import (BalanceEntry, Commission, Holding, MemberAccount, PaymentChannel, PaymentReceipt,
                                   PaymentReceiptEvent, Promoter, Referral, SaleOrder, SaleRefund, TopUp)
    from operations.payments import reconcile_receipt
    from operations.sales import deliver_order, pay_order
    from config.urls import urlpatterns

    settings.DEBUG = True
    settings.ALLOWED_HOSTS = ["127.0.0.1", "testserver"]
    settings.NOVA_ADMIN_LIST_LAYOUT = "workspace"
    settings.NOVA_ADMIN_DASHBOARD_LAYOUT = "workspace"
    settings.PROJECT_ADMIN_COMPACT = options.compact
    call_command("seed_demo", stdout=StringIO())
    call_command("seed_scale_demo", products=1000, categories=120, stdout=StringIO())
    user = get_user_model().objects.create_superuser("workflow-admin", password=None)
    users = {"admin": user}
    if options.with_roles:
        from catalog.demo_roles import ROLE_PERMISSIONS
        call_command("configure_demo_roles", prefix="workflow", stdout=StringIO())
        users.update({role: get_user_model().objects.get(username=f"workflow-{role}") for role in ROLE_PERMISSIONS})
    fixtures = {}
    for engine in ("chromium", "firefox", "webkit"):
        category = Category.objects.create(name=f"Browser {engine}", slug=f"browser-{engine}")
        products = Product.objects.bulk_create([
            Product(name=f"Browser {engine} {index:02}", sku=f"BROWSER-{engine.upper()}-{index:02}",
                    price="12.35", stock=25, category=category) for index in range(24)
        ])
        fixtures[engine] = {"ids": [item.pk for item in products], "category": category.pk,
                            "query": f"BROWSER-{engine.upper()}"}
        member = MemberProfile.objects.create(member_code=f"FIN-{engine.upper()}-MEMBER", name=f"Browser {engine} buyer",
                                               joined_at=date(2026, 1, 1))
        account = MemberAccount.objects.create(customer=member, balance=Decimal("100.00"))
        BalanceEntry.objects.create(account=account, before=0, after=100, operator="browser-fixture", reason="合成期初余额")
        finance_product = Product.objects.create(name=f"Browser {engine} finance goods", sku=f"FIN-{engine.upper()}",
                                                  price=Decimal("10.00"), stock=20, status=Product.Status.ACTIVE)
        promoter_member = MemberProfile.objects.create(member_code=f"FIN-{engine.upper()}-AGENT", name=f"Browser {engine} agent",
                                                        joined_at=date(2026, 1, 1))
        promoter = Promoter.objects.create(member=promoter_member, code=f"fin-{engine}", rate=Decimal("10.00"))
        Referral.objects.create(promoter=promoter, invitee=member, bound_at=timezone.now() - timedelta(days=1))
        channel = PaymentChannel.objects.create(code=f"fin-{engine}", name=f"Browser {engine} channel")
        topup = TopUp.objects.create(number=f"FIN-{engine.upper()}-TOPUP", account=account, channel=channel, amount=Decimal("20.00"))
        receipt = PaymentReceipt.objects.create(order=topup, channel=channel, reference=f"FIN-{engine.upper()}-RECEIPT",
                                                 amount=0, confirmed=False)
        reconcile_receipt(receipt.pk, "browser-fixture")
        paid = SaleOrder.objects.create(number=f"FIN-{engine.upper()}-PAID", account=account, product=finance_product, quantity=2)
        delivered = SaleOrder.objects.create(number=f"FIN-{engine.upper()}-DELIVERED", account=account, product=finance_product, quantity=1)
        pay_order(paid.pk, "browser-fixture")
        pay_order(delivered.pk, "browser-fixture")
        deliver_order(delivered.pk, "browser-fixture")
        fixtures[engine]["finance"] = {"account": account.pk, "product": finance_product.pk, "channel": channel.pk,
                                        "topup": topup.pk, "receipt": receipt.pk, "paid_order": paid.pk,
                                        "delivered_order": delivered.pk, "promoter": promoter.pk}
    cookies = {}
    for role, account in users.items():
        client = Client()
        client.force_login(account)
        cookies[role] = [{"name": settings.SESSION_COOKIE_NAME, "value": client.cookies[settings.SESSION_COOKIE_NAME].value,
                          "domain": "127.0.0.1", "path": "/", "httpOnly": True, "secure": False, "sameSite": "Lax"}]

    def state(request, engine):
        if request.method not in ("GET", "HEAD"):
            return HttpResponseNotAllowed(["GET", "HEAD"])
        if request.user.pk != user.pk or not request.user.is_superuser:
            return JsonResponse({"error": "fixture state requires the synthetic administrator"}, status=403)
        if engine not in fixtures:
            return JsonResponse({"error": "unknown browser fixture"}, status=404)
        ids = fixtures.get(engine, {}).get("ids", [])
        finance = fixtures[engine]["finance"]
        finance_account = MemberAccount.objects.get(pk=finance["account"])
        order_ids = (finance["paid_order"], finance["delivered_order"])
        return JsonResponse({
            "products": list(Product.all_objects.filter(pk__in=ids).order_by("pk").values("pk", "stock", "featured", "category_id")),
            "recycled": list(ProductRecycleEntry.objects.filter(product_id__in=ids).order_by("product_id").values_list("product_id", flat=True)),
            "collections": [{"pk": collection.pk, "featured_product_id": collection.featured_product_id,
                             "product_ids": list(collection.products.order_by("pk").values_list("pk", flat=True)),
                             "stages_count": collection.stages.count(), "notes_count": collection.notes.count()}
                            for collection in ProductCollection.objects.filter(title=f"Browser collection {engine}").order_by("pk")],
            "finance": {
                "account": {"pk": finance_account.pk, "balance": finance_account.balance, "revision": finance_account.revision},
                "product": Product.all_objects.values("pk", "stock").get(pk=finance["product"]),
                "receipt": PaymentReceipt.objects.values("pk", "amount", "confirmed", "result", "processed_at", "operator").get(pk=finance["receipt"]),
                "events": list(PaymentReceiptEvent.objects.filter(receipt_id=finance["receipt"]).order_by("pk").values(
                    "pk", "amount", "result", "previous_result", "evidence_reference", "operator")),
                "orders": list(SaleOrder.objects.filter(pk__in=order_ids).order_by("pk").values("pk", "state", "quantity", "total")),
                "refunds": list(SaleRefund.objects.filter(order_id__in=order_ids).order_by("pk").values(
                    "pk", "order_id", "kind", "amount", "quantity", "stock_before", "stock_after", "held_before", "held_after", "operator")),
                "ledger": list(BalanceEntry.objects.filter(account_id=finance["account"]).order_by("pk").values(
                    "pk", "before", "after", "receipt_id", "sale_id", "refund_id", "reason", "operator")),
                "holding": list(Holding.objects.filter(customer_id=finance_account.customer_id, product_id=finance["product"]).values("quantity")),
                "commissions": list(Commission.objects.filter(order_id=finance["topup"]).order_by("pk").values(
                    "pk", "order_id", "base", "rate", "amount", "earned_at", "settled_at", "settled_by")),
                "promoter": Promoter.objects.values("pk", "available", "frozen", "revision").get(pk=finance["promoter"]),
            },
        })

    urlpatterns[:0] = [path("__review__/ready/", lambda request: JsonResponse({"ready": True})),
                       path("__review__/state/<slug:engine>/", state)]
    options.manifest.parent.mkdir(parents=True, exist_ok=True)
    options.manifest.write_text(json.dumps({"base_url": f"http://127.0.0.1:{options.port}",
                                           "cookies": cookies, "fixtures": fixtures}, indent=2), encoding="utf-8")
    options.manifest.chmod(0o600)
    database = connections["default"]
    assert database.settings_dict["NAME"] == ":memory:"
    application = get_wsgi_application()
    lock = Lock()

    def serialized(environ, respond):
        with lock:
            return application(environ, respond)

    database.inc_thread_sharing()
    try:
        with ThreadedWSGIServer(("127.0.0.1", options.port), WSGIRequestHandler,
                                connections_override={"default": database}) as server:
            server.set_app(StaticFilesHandler(serialized))
            print(f"Synthetic workflow server ready: http://127.0.0.1:{options.port}; manifest: {options.manifest}", flush=True)
            server.serve_forever()
    finally:
        database.dec_thread_sharing()


if __name__ == "__main__":
    main()
