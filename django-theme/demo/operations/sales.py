from uuid import uuid4

from django.db import transaction
from django.db.models import F
from django.db.models.functions import Round
from django.utils import timezone

from catalog.models import Product
from .models import BalanceEntry, Holding, MemberAccount, OrderCase, OrderEntry, SaleDelivery, SaleOrder, SaleRefund
from .payments import BalanceLimit, credit_balance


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
    # Use the same cent-rounded balance for eligibility and the atomic debit.
    account = MemberAccount.objects.filter(pk=order.account_id, customer__active=True).alias(
        rounded_balance=Round("balance", 2))
    if not account.filter(rounded_balance__gte=order.total).update(
            balance=Round(F("rounded_balance") - order.total, 2), revision=F("revision") + 1):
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


@transaction.atomic
def refund_order(pk, operator, *, reason, expected_state):
    """Refund the original full debit; delivered goods must return in the same transaction."""
    reason = reason.strip()
    if not reason or len(reason) > 200:
        raise SaleBlocked("请填写退款原因（最多 200 字）。")
    states = SaleOrder.State
    if expected_state not in (states.PAID, states.DELIVERED):
        raise SaleBlocked("只能为已付款待发货或已发货订单办理退款。")
    returned = expected_state == states.DELIVERED
    state = states.RETURNED if returned else states.REFUNDED
    # The previewed state is a compare-and-swap claim: a stale refund preview cannot
    # silently become a return after another worker dispatches the order.
    if not SaleOrder.objects.filter(pk=pk, state=expected_state).update(state=state):
        raise SaleBlocked("订单已退款或状态已变化，请重新核对后办理。")
    order = SaleOrder.objects.select_related("account").get(pk=pk)
    debit = BalanceEntry.objects.filter(sale=order, account_id=order.account_id).first()
    if debit is None or debit.before - debit.after != order.total:
        raise SaleBlocked("原订单扣款凭据不完整，请先核对余额流水。")
    delivery = SaleDelivery.objects.filter(order=order).first()
    if returned and (delivery is None or delivery.stock_before - delivery.stock_after != order.quantity
                     or delivery.held_after - delivery.held_before != order.quantity):
        raise SaleBlocked("原订单发货凭据不完整，请先核对库存流水。")
    if not returned and delivery is not None:
        raise SaleBlocked("待发货状态与发货凭据不一致，请先核对。")
    try:
        before, after = credit_balance(order.account_id, order.total)
    except BalanceLimit as exc:
        raise SaleBlocked("退款后将超出会员余额上限，尚未退款。") from exc
    now = timezone.now()
    stock = {}
    if returned:
        product = Product.objects.filter(pk=order.product_id)
        if not product.filter(stock__lte=2147483647 - order.quantity).update(
                stock=F("stock") + order.quantity, updated_at=now):
            raise SaleBlocked("退货后将超出商品库存上限或商品已移入回收站，尚未退款。")
        holding = Holding.objects.filter(customer_id=order.account.customer_id, product_id=order.product_id)
        if not holding.filter(quantity__gte=order.quantity).update(quantity=F("quantity") - order.quantity):
            raise SaleBlocked("会员持有量不足，无法完整退回原订单商品，尚未退款。")
        stock_after = product.values_list("stock", flat=True).get()
        held_after = holding.values_list("quantity", flat=True).get()
        stock = {"stock_before": stock_after - order.quantity, "stock_after": stock_after,
                 "held_before": held_after + order.quantity, "held_after": held_after}
    refund = SaleRefund.objects.create(order=order, kind=SaleRefund.Kind.RETURN if returned else SaleRefund.Kind.REFUND,
                                       amount=order.total, quantity=order.quantity if returned else 0,
                                       reason=reason, operator=operator, recorded_at=now, **stock)
    BalanceEntry.objects.create(account_id=order.account_id, refund=refund, before=before, after=after,
                                reason="商城退货退款" if returned else "商城未发货退款", operator=operator, recorded_at=now)
    case = OrderCase.objects.filter(sale=order).first()
    if case:
        OrderCase.objects.filter(pk=case.pk).update(closed=True)
        OrderEntry.objects.create(order=case, kind="payment", reference=f"RF-{refund.pk}", recorded_at=now,
                                  detail=f"{operator} 已全额退款 ¥{order.total:.2f}，原异常单已结案：{reason}"[:200])
    # Commissions originate from top-ups, not sales. A sale refund must not reverse them.
    return refund
