"""Populate the local operating records and their initial price snapshots."""
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.utils import timezone

from catalog.models import MemberProfile, Product
from .models import (Application, ApplicationEvent, BalanceEntry, Batch, DemoSite, Feed, Holding, MemberAccount,
                     OrderCase, OrderEntry, PaymentChannel, PaymentReceipt, Quote, Review, SaleOrder, SiteProduct, SourceOffer, TopUp,
                     VoucherBatch)
from .models import PayoutReceipt, Promoter, Referral, Withdrawal
from .payments import reconcile_receipt
from .promotions import record_payout, review_withdrawal, settle_commission, submit_withdrawal
from .sales import deliver_order, pay_order
from .seed_finance import seed_finance
from .vouchers import issue_batch, redeem_voucher


def seed_operations(products):
    now = timezone.now()
    for name, domain, theme, keys in (
        ("主站", "studio.example.test", "studio", ("KEYBOARD", "ORGANIZER")),
        ("城市分店", "forest.example.test", "forest", ("BACKPACK", "WALLET")),
    ):
        site, created = DemoSite.objects.get_or_create(domain=domain, defaults={"name": name, "theme": theme})
        if created:
            for position, key in enumerate(keys, 1):
                product = Product.objects.filter(sku="NOVA-DEMO-" + key).first()
                if product:
                    SiteProduct.objects.create(site=site, product=product, position=position)

    feeds = [
        ("云集市场", "CNY", "最低在售价", 30, ["389", "86", "319"], [1, 2, 1]),
        ("北岸报价", "USD", "最低在售价", 60, ["54", "12.50", "46"], [36, 1, 1]),
        ("潮汐指数", "CNY", "昨日成交中位数", 1440, [None, "82", "309"], [0, 10, 14]),
    ]
    for name, currency, metric, interval, amounts, ages in feeds:
        feed, created = Feed.objects.get_or_create(name=name, defaults={
            "currency": currency, "metric": metric, "interval": interval,
        })
        if created:
            batch = Batch.objects.create(feed=feed, kind="seed", created_at=now)
            for product, amount, age in zip(products, amounts, ages):
                if product:
                    data = dict(product=product, amount=Decimal(amount) if amount else None,
                                sampled_at=now - timedelta(hours=age), note="" if amount else "该样本无已完成成交")
                    SourceOffer.objects.create(feed=feed, **data)
                    Quote.objects.create(batch=batch, **data)

    members = [MemberProfile.objects.get(member_code=f"NOVA-DEMO-M{i:03}") for i in range(1, 6)]
    for member, balance in zip(members, (28, 0, 0, 0, 0)):
        account, created = MemberAccount.objects.get_or_create(customer=member, defaults={"balance": balance})
        if created and balance:
            BalanceEntry.objects.create(account=account, before=0, after=balance, operator="初始化", reason="期初余额")
    cases = [
        ("EX-1001", products[0], members[0], "399", "stock", [
            ("09:10", "order", "", "订单已创建"), ("09:12", "payment", "TX-8101", "已核实付款"),
            ("09:14", "stock", "", "等待入库")]),
        ("EX-1002", products[2], members[2], "329", "check", [
            ("10:22", "order", "", "订单已创建"), ("10:53", "payment", "", "尚未收到支付确认")]),
        ("EX-1003", products[1], members[3], "89", "refund", [
            ("11:04", "payment", "TX-8103", "已核实原付款"), ("11:21", "stock", "WH-8103", "已退回仓库"),
            ("11:25", "payment", "RF-8103", "退款待渠道确认")]),
    ]
    for number, product, member, amount, issue, entries in cases:
        order, created = OrderCase.objects.get_or_create(number=number, defaults={
            "product": product, "customer": member, "amount": amount, "issue": issue})
        if created:
            for clock, kind, ref, detail in entries:
                stamp = timezone.make_aware(datetime.combine(timezone.localdate(), time.fromisoformat(clock)))
                OrderEntry.objects.create(order=order, kind=kind, reference=ref, detail=detail, recorded_at=stamp)

    for name, scope in (("仓储协作端", "读取商品、读取库存"), ("经营报表端", "读取价格摘要"),
                        ("对账归档端", "读取订单回执")):
        app, created = Application.objects.get_or_create(name=name, defaults={"scope": scope})
        if created:
            ApplicationEvent.objects.create(application=app, operator="初始化", result="已登记接入应用")
    for number, member, order in (("RV-2001", members[0], OrderCase.objects.get(number="EX-1001")),
                                  ("RV-2002", members[1], None)):
        _, created = Review.objects.get_or_create(number=number, defaults={"customer": member, "order": order})
        if created and order and order.product_id:
            Holding.objects.get_or_create(customer=member, product_id=order.product_id, defaults={"quantity": 2})

    closed_order, created = OrderCase.objects.get_or_create(number="EX-1004", defaults={
        "customer": members[4], "product": products[1], "amount": "89", "issue": "refund", "closed": True})
    if created:
        OrderEntry.objects.create(order=closed_order, kind="stock", reference="WH-8104", detail="已确认退库",
                                  recorded_at=now - timedelta(days=2))
        OrderEntry.objects.create(order=closed_order, kind="payment", reference="RF-8104", detail="退款已到账",
                                  recorded_at=now - timedelta(days=1))
    completed, created = Review.objects.get_or_create(number="RV-2003", defaults={
        "customer": members[4], "order": closed_order, "status": "reviewed"})
    if created:
        completed.decisions.create(operator="运营值班员", result="完成核对", note="退款已到账，账户余额和持有量已结清。")

    seed_payments(members[0].operations_account)
    seed_finance()


def seed_payments(existing_account):
    counter, _ = PaymentChannel.objects.get_or_create(code="demo-counter", defaults={"name": "柜台收款"})
    transfer, _ = PaymentChannel.objects.get_or_create(code="demo-transfer", defaults={"name": "转账收款"})
    account, new_account = MemberAccount.objects.get_or_create(customer=MemberProfile.objects.get(member_code="NOVA-DEMO-M006"))
    examples = (
        ("RC-1001", existing_account, counter, "128.50", "128.50", True),
        ("RC-1002", existing_account, transfer, "100.00", "98.00", True),
        ("RC-1003", account, transfer, "49.90", "49.90", True),
        ("RC-1004", existing_account, counter, "29.00", "0.00", False),
    )
    for number, owner, channel, due, paid, confirmed in examples:
        order, created = TopUp.objects.get_or_create(number=number, defaults={
            "account": owner, "channel": channel, "amount": Decimal(due)})
        if not created:
            continue
        receipt = PaymentReceipt.objects.create(order=order, channel=channel, reference=f"PAY-{number[3:]}",
                                                amount=Decimal(paid), confirmed=confirmed)
        if number in ("RC-1002", "RC-1004"):
            reconcile_receipt(receipt.pk, "初始化")
        if number == "RC-1003" and new_account:
            # A posted example can credit a newly created demo account only.
            reconcile_receipt(receipt.pk, "初始化")
            duplicate = PaymentReceipt.objects.create(order=order, channel=channel, reference="PAY-1003-R",
                                                     amount=Decimal(paid), confirmed=True)
            reconcile_receipt(duplicate.pk, "初始化")


def seed_sales(product, customer):
    numbers = ("SO-1001", "SO-1002", "SO-1003", "SO-1004")
    if SaleOrder.objects.filter(number__in=numbers).exists():
        return
    account, created = MemberAccount.objects.get_or_create(customer=customer, defaults={"balance": Decimal("300.00")})
    if not created:
        return
    BalanceEntry.objects.create(account=account, before=0, after=account.balance, operator="初始化", reason="期初余额")
    orders = [SaleOrder.objects.create(number=number, account=account, product=product, quantity=quantity)
              for number, quantity in zip(numbers, (1, 1, 2, 2))]
    for order in orders[1:]:
        pay_order(order.pk, "初始化")
    # Two orders need the last units. The second dispatch opens a real stock case.
    for order in orders[2:]:
        deliver_order(order.pk, "初始化")


def seed_vouchers(new_customer):
    VoucherBatch.objects.get_or_create(number="VC-1002", defaults={"amount": Decimal("50.00"), "quantity": 5})
    batch, created = VoucherBatch.objects.get_or_create(number="VC-1001", defaults={"amount": Decimal("20.00"), "quantity": 3})
    if not created:
        return
    issue_batch(batch.pk, "初始化")
    if new_customer is not None:
        account = MemberAccount.objects.create(customer=new_customer)
        redeem_voucher(batch.vouchers.get(sequence=1).code, account.pk, "初始化")


def seed_promotions(invitee):
    member = MemberProfile.objects.get(member_code="NOVA-DEMO-M006")
    topups = (("RC-P1001", "200.00"), ("RC-P1002", "100.00"), ("RC-P1003", "50.00"))
    withdrawals = (("WD-1001", "5.00"), ("WD-1002", "3.00"), ("WD-1003", "2.00"),
                   ("WD-1004", "1.00"), ("WD-1005", "4.00"))
    if (Promoter.objects.filter(member=member).exists() or Promoter.objects.filter(code="NOVA-AGENT").exists()
            or TopUp.objects.filter(number__in=[number for number, _ in topups]).exists()
            or Withdrawal.objects.filter(number__in=[number for number, _ in withdrawals]).exists()
            or PaymentChannel.objects.filter(code="demo-promo").exists()
            or PayoutReceipt.objects.filter(reference="DEMO-WD-1004").exists()):
        return
    promoter = Promoter.objects.create(member=member, code="NOVA-AGENT", rate=Decimal("10"))
    Referral.objects.create(promoter=promoter, invitee=invitee)
    account = MemberAccount.objects.create(customer=invitee)
    channel = PaymentChannel.objects.create(name="推广演示收款", code="demo-promo")
    for number, amount in topups:
        order = TopUp.objects.create(number=number, account=account, channel=channel, amount=Decimal(amount))
        receipt = PaymentReceipt.objects.create(order=order, channel=channel, reference=f"PAY-{number}", amount=order.amount)
        if number != "RC-P1003":
            reconcile_receipt(receipt.pk, "初始化")
        if number == "RC-P1001":
            settle_commission(order.commission.pk, "初始化")
    for number, amount in withdrawals:
        item = Withdrawal.objects.create(promoter=promoter, number=number, amount=Decimal(amount))
        if number != "WD-1002":
            submit_withdrawal(item.pk, "初始化")
        if number in ("WD-1003", "WD-1004", "WD-1005"):
            review_withdrawal(item.pk, "初始化", approve=number != "WD-1003")
        if number == "WD-1004":
            record_payout(item.pk, "DEMO-WD-1004", "初始化")
