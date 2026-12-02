"""One isolated, linked funding/fulfillment/after-sales story; never replay existing IDs."""
from datetime import date
from decimal import Decimal

from django.db import transaction

from catalog.models import MemberProfile, Product
from .models import DemoSite, MemberAccount, PaymentChannel, PaymentReceipt, SaleOrder, SiteGroup, SiteProduct, TopUp
from .payments import confirm_receipt, reconcile_receipt
from .sales import deliver_order, pay_order, refund_order


@transaction.atomic
def seed_finance():
    member_code, sku = "NOVA-FINANCE-MEMBER", "NOVA-FINANCE-MEMO"
    numbers = ("SO-F1001", "SO-F1002", "SO-F1003", "SO-F1004")
    if (MemberProfile.objects.filter(member_code=member_code).exists()
            or Product.all_objects.filter(sku=sku).exists()
            or DemoSite.objects.filter(domain="finance.example.test").exists()
            or SiteGroup.objects.filter(name="资金流程演示组").exists()
            or PaymentChannel.objects.filter(code="demo-finance").exists()
            or TopUp.objects.filter(number__in=("RC-F1001", "RC-F1002")).exists()
            or PaymentReceipt.objects.filter(reference__in=("PAY-RC-F1001", "PAY-RC-F1002")).exists()
            or SaleOrder.objects.filter(number__in=numbers).exists()):
        return
    customer = MemberProfile.objects.create(member_code=member_code, name="叶书宁（资金流程演示）", joined_at=date(2026, 9, 20))
    account = MemberAccount.objects.create(customer=customer)
    product = Product.objects.create(sku=sku, name="Note 退货演示便笺", price=Decimal("29.00"), stock=2,
                                     status=Product.Status.ACTIVE, image_key="3")
    group = SiteGroup.objects.create(name="资金流程演示组")
    site = DemoSite.objects.create(name="资金流程演示店", domain="finance.example.test", group=group)
    SiteProduct.objects.create(site=site, product=product)
    channel = PaymentChannel.objects.create(code="demo-finance", name="资金流程演示收款")
    operator = "初始化"
    for number, amount in (("RC-F1001", "200.00"), ("RC-F1002", "500.00")):
        topup = TopUp.objects.create(number=number, account=account, channel=channel, amount=Decimal(amount), site=site)
        receipt = PaymentReceipt.objects.create(order=topup, channel=channel, reference=f"PAY-{number}",
                                                amount=0, confirmed=False)
        reconcile_receipt(receipt.pk, operator)
        if number == "RC-F1002":
            confirm_receipt(receipt.pk, channel_id=channel.pk, amount=topup.amount, evidence_reference="CONFIRM-F1002",
                            note="合成渠道凭据：首次尚未收款，后续确认实收 500.00 元。", operator=operator)
    orders = [SaleOrder.objects.create(number=number, account=account, site=site, product=product, quantity=quantity)
              for number, quantity in zip(numbers, (1, 2, 1, 2))]
    for order in orders:
        pay_order(order.pk, operator)
    # Persist one completed return, then use its restored units for the next real order.
    deliver_order(orders[3].pk, operator)
    refund_order(orders[3].pk, operator, reason="合成示例：完整退回两件便笺并退回余额。", expected_state=SaleOrder.State.DELIVERED)
    refund_order(orders[2].pk, operator, reason="合成示例：尚未发货，会员申请全额退款。", expected_state=SaleOrder.State.PAID)
    deliver_order(orders[1].pk, operator)
    deliver_order(orders[0].pk, operator)  # The remaining paid order opens a genuine stock case.
