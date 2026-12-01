from uuid import uuid4

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from catalog.models import Product
from .models import BalanceEntry, Holding, MemberAccount, OrderCase, OrderEntry, SaleDelivery, SaleOrder


class SaleBlocked(Exception):
    """An operator can resolve the condition and retry the same order."""


@transaction.atomic
def pay_order(pk, operator):
    states = SaleOrder.State
    if not SaleOrder.objects.filter(pk=pk, state=states.UNPAID).update(state=states.PAID):
        return "不在待付款状态，已跳过"
    order = SaleOrder.objects.get(pk=pk)
    if not Product.objects.filter(pk=order.product_id, status=Product.Status.ACTIVE).exists():
        raise SaleBlocked("商品已下架，请取消未付款订单")
    account = MemberAccount.objects.filter(pk=order.account_id, customer__active=True)
    if not account.filter(balance__gte=order.total).update(balance=F("balance") - order.total, revision=F("revision") + 1):
        raise SaleBlocked("账户未启用或余额不足，仍待付款")
    after = account.values_list("balance", flat=True).get()
    BalanceEntry.objects.create(account_id=order.account_id, sale=order, before=after + order.total, after=after,
                                operator=operator, reason="商城订单付款")
    return "已付款"


@transaction.atomic
def move_stock(order, operator):
    product = Product.objects.filter(pk=order.product_id)
    if not product.filter(stock__gte=order.quantity).update(stock=F("stock") - order.quantity, updated_at=timezone.now()):
        raise SaleBlocked("商品库存不足或已移入回收站")
    holding, _ = Holding.objects.get_or_create(customer_id=order.account.customer_id, product_id=order.product_id,
                                              defaults={"quantity": 0})
    if not Holding.objects.filter(pk=holding.pk, quantity__lte=2147483647 - order.quantity).update(
            quantity=F("quantity") + order.quantity):
        raise SaleBlocked("入库后将超出会员持有量上限")
    stock = product.values_list("stock", flat=True).get()
    holding.refresh_from_db(fields=["quantity"])
    SaleDelivery.objects.create(order=order, stock_before=stock + order.quantity, stock_after=stock,
                                held_before=holding.quantity - order.quantity, held_after=holding.quantity,
                                operator=operator)


@transaction.atomic
def deliver_order(pk, operator):
    states = SaleOrder.State
    # Claim first. Two workers cannot dispatch or open a stock case twice.
    if not SaleOrder.objects.filter(pk=pk, state=states.PAID).update(state=states.DELIVERED):
        return "不在待发货状态，已跳过"
    order = SaleOrder.objects.select_related("account").get(pk=pk)
    try:
        move_stock(order, operator)
    except SaleBlocked as problem:
        SaleOrder.objects.filter(pk=pk).update(state=states.PAID)
        case, created = OrderCase.objects.get_or_create(sale=order, defaults={
            "number": "MS-" + uuid4().hex[:16].upper(), "customer_id": order.account.customer_id,
            "product_id": order.product_id, "amount": order.total, "issue": "stock"})
        if created or case.closed:
            if case.closed:
                OrderCase.objects.filter(pk=case.pk).update(closed=False)
            OrderEntry.objects.create(order=case, kind="stock", reference=order.number,
                                      detail=f"{operator} 发货未完成：{problem}")
        return f"{problem}，待异常核对"
    case = OrderCase.objects.filter(sale=order).first()
    if case:
        OrderCase.objects.filter(pk=case.pk).update(closed=True)
        OrderEntry.objects.create(order=case, kind="stock", reference=order.number, detail=f"{operator} 已完成发货并结案")
    return "已发货"


def cancel_order(pk, operator):
    cancelled = SaleOrder.objects.filter(pk=pk, state=SaleOrder.State.UNPAID).update(
        state=SaleOrder.State.CANCELLED, cancelled_at=timezone.now(), cancelled_by=operator)
    return "已取消" if cancelled else "不在待付款状态，已跳过"
