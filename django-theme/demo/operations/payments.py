from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import BalanceEntry, MemberAccount, PaymentReceipt, TopUp
from .promotions import accrue_commission


class BalanceLimit(Exception):
    """Leave the receipt pending if the account cannot hold the credit."""


def credit_balance(account_id, amount):
    """Increase a single account inside the caller's posting transaction."""
    accounts = MemberAccount.objects.filter(pk=account_id)
    if not accounts.filter(balance__lte=Decimal("99999999.99") - amount).update(
            balance=F("balance") + amount, revision=F("revision") + 1):
        raise BalanceLimit
    after = accounts.values_list("balance", flat=True).get()
    return after - amount, after


@transaction.atomic
def reconcile_receipt(receipt_id, operator):
    now = timezone.now()
    result = PaymentReceipt.Result
    # Claim with a write first so competing SQLite workers serialize before reading.
    claimed = PaymentReceipt.objects.filter(pk=receipt_id, processed_at__isnull=True).update(
        processed_at=now, operator=operator)
    if not claimed:
        return None
    receipt = PaymentReceipt.objects.select_related("order").get(pk=receipt_id)
    order = receipt.order
    if receipt.channel_id != order.channel_id:
        outcome = result.CHANNEL
    elif not receipt.confirmed:
        outcome = result.UNCONFIRMED
    elif receipt.amount != order.amount:
        outcome = result.AMOUNT
    elif not TopUp.objects.filter(pk=order.pk, credited_at__isnull=True).update(credited_at=now):
        outcome = result.DUPLICATE
    else:
        before, after = credit_balance(order.account_id, order.amount)
        BalanceEntry.objects.create(account_id=order.account_id, receipt=receipt, before=before,
                                    after=after, operator=operator, reason="充值入账", recorded_at=now)
        accrue_commission(order, now)
        outcome = result.CREDITED
    PaymentReceipt.objects.filter(pk=receipt.pk).update(result=outcome)
    return outcome
