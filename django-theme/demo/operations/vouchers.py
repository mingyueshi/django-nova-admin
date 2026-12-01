from secrets import token_hex

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import BalanceEntry, MemberAccount, Voucher, VoucherBatch, VoucherRedemption
from .payments import BalanceLimit, credit_balance


def new_code():
    value = token_hex(12).upper()
    return "-".join(value[i:i + 6] for i in range(0, len(value), 6))


@transaction.atomic
def issue_batch(batch_id, operator):
    claimed = VoucherBatch.objects.filter(pk=batch_id, issued_at__isnull=True).update(
        issued_at=timezone.now(), issued_by=operator, revision=F("revision") + 1)
    if not claimed:
        return 0
    quantity = VoucherBatch.objects.values_list("quantity", flat=True).get(pk=batch_id)
    Voucher.objects.bulk_create([
        Voucher(batch_id=batch_id, sequence=index, code=new_code()) for index in range(1, quantity + 1)
    ])
    return quantity


class RedemptionError(Exception):
    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


@transaction.atomic
def redeem_voucher(code, account_id, operator):
    now = timezone.now()
    vouchers = Voucher.objects.filter(code=code.strip().upper())
    if not vouchers.filter(redeemed_at__isnull=True).update(redeemed_at=now):
        raise RedemptionError("code", "该兑换码已使用。" if vouchers.exists() else "找不到该兑换码。")
    if not MemberAccount.objects.select_for_update().filter(pk=account_id, customer__active=True).exists():
        raise RedemptionError("account", "请选择已启用会员的账户。")
    voucher = vouchers.select_related("batch").get()
    amount = voucher.batch.amount
    try:
        before, after = credit_balance(account_id, amount)
    except BalanceLimit as exc:
        raise RedemptionError("account", "到账后将超出余额上限，兑换码仍可使用。") from exc
    redemption = VoucherRedemption.objects.create(
        voucher=voucher, account_id=account_id, amount=amount, operator=operator, recorded_at=now)
    BalanceEntry.objects.create(account_id=account_id, redemption=redemption, before=before, after=after,
                                reason="兑换码入账", operator=operator, recorded_at=now)
    return redemption
