from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F
from django.db.models.functions import Round
from django.utils import timezone

from .models import BalanceEntry, MemberAccount, PaymentReceipt, PaymentReceiptEvent, TopUp
from .promotions import accrue_commission


class BalanceLimit(Exception):
    """Leave the receipt pending if the account cannot hold the credit."""


class ConfirmationError(Exception):
    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


def credit_balance(account_id, amount):
    """Increase a single account inside the caller's posting transaction."""
    # Normalize legacy SQLite residue in the limit check as well as the write.
    accounts = MemberAccount.objects.filter(pk=account_id).alias(rounded_balance=Round("balance", 2))
    if not accounts.filter(rounded_balance__lte=Decimal("99999999.99") - amount).update(
            balance=Round(F("rounded_balance") + amount, 2), revision=F("revision") + 1):
        raise BalanceLimit
    after = accounts.values_list("balance", flat=True).get()
    return after - amount, after


def post_receipt(receipt, now, operator):
    """Called only after receipt evidence has been checked in a posting transaction."""
    order = receipt.order
    if not TopUp.objects.filter(pk=order.pk, credited_at__isnull=True).update(credited_at=now):
        return PaymentReceipt.Result.DUPLICATE
    before, after = credit_balance(order.account_id, order.amount)
    BalanceEntry.objects.create(account_id=order.account_id, receipt=receipt, before=before,
                                after=after, operator=operator, reason="充值入账", recorded_at=now)
    accrue_commission(order, now)
    return PaymentReceipt.Result.CREDITED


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
    else:
        outcome = post_receipt(receipt, now, operator)
    PaymentReceipt.objects.filter(pk=receipt.pk).update(result=outcome)
    return outcome


@transaction.atomic
def confirm_receipt(receipt_id, *, channel_id, amount, evidence_reference, note, operator):
    """Append a channel confirmation without changing the receipt's original evidence."""
    evidence_reference, note = evidence_reference.strip(), note.strip()
    if not evidence_reference or len(evidence_reference) > 80:
        raise ConfirmationError("evidence_reference", "请填写有效的补充凭据编号（最多 80 字）。")
    if not note or len(note) > 200:
        raise ConfirmationError("note", "请说明确认或更正依据（最多 200 字）。")
    try:
        amount = Decimal(amount)
        valid = amount.is_finite() and 0 < amount <= Decimal("99999999.99") and amount == amount.quantize(Decimal(".01"))
    except (InvalidOperation, TypeError, ValueError):
        valid = False
    if not valid:
        raise ConfirmationError("amount", "确认金额须为有效的正数金额，最多两位小数。")
    results = PaymentReceipt.Result
    # A conditional write serializes SQLite workers before the original evidence is read.
    # Keep the old result/time until the new event has captured them.
    receipts = PaymentReceipt.objects.filter(pk=receipt_id)
    if not receipts.filter(confirmed=False, result__in=(results.PENDING, results.UNCONFIRMED)).update(result=F("result")):
        raise ConfirmationError(None, "该回执已追加确认或当前状态无需补充确认，请查看最新记录。")
    receipt = receipts.select_related("order").get()
    if channel_id != receipt.channel_id or channel_id != receipt.order.channel_id:
        raise ConfirmationError("channel", "确认渠道必须与原回执及充值订单一致。")
    if amount != receipt.order.amount:
        raise ConfirmationError("amount", "确认实收金额与充值订单应收金额不符，未入账。")
    now = timezone.now()
    outcome = post_receipt(receipt, now, operator)
    event = PaymentReceiptEvent.objects.create(
        receipt=receipt, channel_id=channel_id, amount=amount, evidence_reference=evidence_reference, note=note,
        previous_result=receipt.result, previous_processed_at=receipt.processed_at, previous_operator=receipt.operator,
        result=outcome, operator=operator, recorded_at=now)
    receipts.update(result=outcome, processed_at=now, operator=operator)
    return event
