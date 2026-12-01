from decimal import Decimal, ROUND_HALF_UP

from django.db import IntegrityError, transaction
from django.db.models import F
from django.db.models.functions import Round
from django.utils import timezone

from .models import AgentMovement, Commission, PayoutReceipt, Promoter, Referral, Withdrawal


class PromotionError(Exception):
    """The requested posting cannot be applied to the current records."""


def accrue_commission(order, credited_at):
    # The payment posting owns this transaction and already claimed the unique order.
    referral = Referral.objects.select_related("promoter").filter(
        invitee_id=order.account.customer_id, bound_at__lte=order.created_at).first()
    if referral:
        rate = referral.promoter.rate
        amount = (order.amount * rate / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if amount > 0:
            Commission.objects.create(order=order, referral=referral, base=order.amount,
                                      rate=rate, amount=amount, earned_at=credited_at)


def move_funds(promoter_id, available_delta, frozen_delta, kind, operator, *, commission=None, withdrawal=None):
    accounts = Promoter.objects.filter(pk=promoter_id, available__gte=-available_delta, frozen__gte=-frozen_delta)
    # Reserve room for frozen money too, so a rejection can always release the hold.
    net_credit = available_delta + frozen_delta
    if net_credit > 0:
        accounts = accounts.filter(available__lte=Round(Decimal("9999999999.99") - net_credit - F("frozen"), 2))
    updated = accounts.update(available=Round(F("available") + available_delta, 2),
                              frozen=Round(F("frozen") + frozen_delta, 2), revision=F("revision") + 1)
    if not updated:
        if net_credit > 0:
            raise PromotionError("结算后代理余额将超出上限。")
        if available_delta < 0:
            raise PromotionError("代理可用余额不足。")
        raise PromotionError("该笔提现所需的冻结余额不足。")
    available, frozen = Promoter.objects.values_list("available", "frozen").get(pk=promoter_id)
    AgentMovement.objects.create(promoter_id=promoter_id, kind=kind, operator=operator,
                                commission=commission, withdrawal=withdrawal,
                                available_before=available - available_delta, available_after=available,
                                frozen_before=frozen - frozen_delta, frozen_after=frozen)


@transaction.atomic
def settle_commission(pk, operator):
    if not Commission.objects.filter(pk=pk, settled_at__isnull=True).update(settled_at=timezone.now(), settled_by=operator):
        raise PromotionError("佣金已结算或不存在。")
    item = Commission.objects.select_related("referral").get(pk=pk)
    move_funds(item.referral.promoter_id, item.amount, 0, AgentMovement.Kind.SETTLE, operator, commission=item)


@transaction.atomic
def submit_withdrawal(pk, operator):
    if not Withdrawal.objects.filter(pk=pk, status=Withdrawal.Status.DRAFT).update(
            status=Withdrawal.Status.PENDING, submitted_at=timezone.now(), submitted_by=operator):
        raise PromotionError("只能提交草稿提现单。")
    item = Withdrawal.objects.get(pk=pk)
    move_funds(item.promoter_id, -item.amount, item.amount, AgentMovement.Kind.HOLD, operator, withdrawal=item)


@transaction.atomic
def review_withdrawal(pk, operator, *, approve):
    status = Withdrawal.Status.APPROVED if approve else Withdrawal.Status.REJECTED
    if not Withdrawal.objects.filter(pk=pk, status=Withdrawal.Status.PENDING).update(
            status=status, reviewed_at=timezone.now(), reviewed_by=operator):
        raise PromotionError("只能审核待审核的提现单。")
    if not approve:
        item = Withdrawal.objects.get(pk=pk)
        move_funds(item.promoter_id, item.amount, -item.amount, AgentMovement.Kind.RELEASE, operator, withdrawal=item)


@transaction.atomic
def record_payout(pk, reference, operator):
    reference = reference.strip()
    if not reference or len(reference) > 64:
        raise PromotionError("请输入有效的打款凭证号（最多 64 字）。")
    if not Withdrawal.objects.filter(pk=pk, status=Withdrawal.Status.APPROVED).update(status=Withdrawal.Status.PAID):
        raise PromotionError("只能为已审核、待打款的提现单登记凭证。")
    item = Withdrawal.objects.get(pk=pk)
    try:
        with transaction.atomic():
            receipt = PayoutReceipt.objects.create(withdrawal=item, reference=reference, operator=operator)
    except IntegrityError:
        if PayoutReceipt.objects.filter(reference=reference).exists():
            raise PromotionError("该打款凭证号已登记。") from None
        raise
    move_funds(item.promoter_id, 0, -item.amount, AgentMovement.Kind.PAY, operator, withdrawal=item)
    return receipt
