from datetime import datetime, time, timedelta
from decimal import Decimal

from django.utils import timezone

from .models import (BalanceEntry, BusinessReport, DemoSite, MemberAccount, PaymentChannel, PaymentReceipt,
                     SaleDelivery, SaleOrder, SiteGroup, SiteProduct, TopUp)
from .payments import reconcile_receipt
from .reports import refresh_report
from .sales import cancel_order, deliver_order, pay_order


def seed_reports(product, customer):
    # Only the dedicated, newly created product and member may participate in these postings.
    stores = (("滨江门店", "riverside.example.test"), ("湖畔门店", "lakeside.example.test"), ("线上直营店", "direct.example.test"))
    group_names = ("华东门店组", "线上直营组")
    if (DemoSite.objects.filter(domain__in=[domain for _, domain in stores]).exists()
            or SiteGroup.objects.filter(name__in=group_names).exists()
            or PaymentChannel.objects.filter(code="demo-report").exists()
            or TopUp.objects.filter(number__in=[f"RC-R100{i}" for i in range(1, 6)]).exists()
            or SaleOrder.objects.filter(number__in=[f"SO-R100{i}" for i in range(1, 6)]).exists()):
        return
    east, online = [SiteGroup.objects.create(name=name) for name in group_names]
    sites = []
    for (name, domain), group in zip(stores, (east, east, online)):
        site = DemoSite.objects.create(name=name, domain=domain, group=group)
        SiteProduct.objects.create(site=site, product=product)
        sites.append(site)
    account = MemberAccount.objects.create(customer=customer)
    channel = PaymentChannel.objects.create(name="门店演示收款", code="demo-report")
    operator = "初始化"
    now = timezone.now()
    tz = timezone.get_default_timezone()
    today = timezone.localdate(now, tz)
    last_day = today.replace(day=1) - timedelta(days=1)
    previous = datetime.combine(last_day, time(12), tz)

    def recharge(number, site, amount, stamp):
        order = TopUp.objects.create(number=number, site=site, account=account, channel=channel,
                                     amount=Decimal(amount), created_at=stamp)
        receipt = PaymentReceipt.objects.create(order=order, channel=channel, amount=order.amount,
                                               reference=f"PAY-{number}", received_at=stamp)
        reconcile_receipt(receipt.pk, operator)
        # Date the newly seeded receipts and ledger entries together for historical reports.
        TopUp.objects.filter(pk=order.pk).update(credited_at=stamp)
        PaymentReceipt.objects.filter(pk=receipt.pk).update(processed_at=stamp)
        BalanceEntry.objects.filter(receipt=receipt).update(recorded_at=stamp)

    def sale(number, site, quantity, stamp):
        return SaleOrder.objects.create(number=number, site=site, account=account, product=product,
                                        quantity=quantity, created_at=stamp)

    def pay(item, stamp, *, dispatch=False):
        pay_order(item.pk, operator)
        BalanceEntry.objects.filter(sale=item).update(recorded_at=stamp)
        if dispatch:
            deliver_order(item.pk, operator)
            SaleDelivery.objects.filter(order=item).update(recorded_at=stamp)

    riverside, lakeside, direct = sites
    recharge("RC-R1001", riverside, "300", previous)
    recharge("RC-R1002", lakeside, "180", previous)
    pay(sale("SO-R1001", riverside, 1, previous), previous, dispatch=True)
    carried = sale("SO-R1002", lakeside, 2, previous)
    recharge("RC-R1003", riverside, "120", now)
    recharge("RC-R1004", lakeside, "80", now)
    recharge("RC-R1005", direct, "60", now)
    pay(carried, now, dispatch=True)
    pay(sale("SO-R1003", riverside, 1, now), now)
    sale("SO-R1004", lakeside, 1, now)
    cancelled = sale("SO-R1005", direct, 1, now)
    cancel_order(cancelled.pk, operator)
    SaleOrder.objects.filter(pk=cancelled.pk).update(cancelled_at=now)

    for day in (last_day, today):
        for period, start in ((BusinessReport.Period.DAY, day), (BusinessReport.Period.MONTH, day.replace(day=1))):
            report, created = BusinessReport.objects.get_or_create(period=period, start=start, defaults={"generated_by": operator})
            if created:
                refresh_report(report.pk, operator)
