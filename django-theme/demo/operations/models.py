from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from catalog.models import Product


class Versioned(models.Model):
    revision = models.PositiveIntegerField("记录版本", default=1, editable=False)

    class Meta:
        abstract = True


class SiteGroup(models.Model):
    name = models.CharField("分组名称", max_length=80, unique=True)

    class Meta:
        verbose_name = verbose_name_plural = "站点分组"
        ordering = ["name"]

    def __str__(self):
        return self.name


class DemoSite(Versioned):
    group = models.ForeignKey(SiteGroup, verbose_name="所属分组", related_name="sites", null=True, blank=True,
                              on_delete=models.PROTECT)
    name = models.CharField("站点名称", max_length=80)
    domain = models.CharField("域名", max_length=100, unique=True)
    usd_rate = models.DecimalField("美元折算率", max_digits=6, decimal_places=3, default="7.000", validators=[MinValueValidator(Decimal("0.001"))])
    markup = models.DecimalField("加价比例（%）", max_digits=5, decimal_places=2, default="8.00", validators=[MinValueValidator(0), MaxValueValidator(100)])
    stale_hours = models.PositiveIntegerField("报价滞后阈值（小时）", default=24, validators=[MinValueValidator(1), MaxValueValidator(720)])
    theme = models.CharField("店铺模板", max_length=16, choices=[("studio", "靛蓝画廊"), ("forest", "林间商店")], default="studio")
    maintenance = models.BooleanField("维护中", default=False)

    class Meta:
        verbose_name = verbose_name_plural = "站点配置"

    def __str__(self):
        return self.name


class SiteProduct(models.Model):
    site = models.ForeignKey(DemoSite, verbose_name="站点", related_name="listings", on_delete=models.CASCADE)
    product = models.ForeignKey("catalog.Product", verbose_name="商品", on_delete=models.PROTECT)
    position = models.PositiveIntegerField("展示顺序", default=1)

    class Meta:
        verbose_name = verbose_name_plural = "站点选品"
        ordering = ["position", "pk"]
        constraints = [models.UniqueConstraint(fields=["site", "product"], name="ops_site_product")]

    def __str__(self):
        return str(self.product)


class Feed(Versioned):
    name = models.CharField("来源名称", max_length=80, unique=True)
    currency = models.CharField("原币", max_length=3, choices=[("CNY", "人民币"), ("USD", "美元")])
    metric = models.CharField("报价口径", max_length=40)
    interval = models.PositiveIntegerField("采集间隔（分钟）", default=60, validators=[MinValueValidator(1)])
    active = models.BooleanField("运行中", default=False)
    tested = models.BooleanField("已试运行", default=False)
    cursor = models.PositiveIntegerField("已执行周期", default=0)

    class Meta:
        verbose_name = verbose_name_plural = "采集来源与计划"

    def __str__(self):
        return self.name


class SourceOffer(models.Model):
    feed = models.ForeignKey(Feed, verbose_name="来源", related_name="offers", on_delete=models.CASCADE)
    product = models.ForeignKey("catalog.Product", verbose_name="商品", on_delete=models.PROTECT)
    amount = models.DecimalField("原币报价", max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    sampled_at = models.DateTimeField("来源报价时间", default=timezone.now)
    note = models.CharField("报价说明", max_length=120, blank=True)

    class Meta:
        verbose_name = verbose_name_plural = "来源报价"
        constraints = [models.UniqueConstraint(fields=["feed", "product"], name="ops_feed_product")]

    def __str__(self):
        return f"{self.feed} · {self.product}"


class Batch(models.Model):
    feed = models.ForeignKey(Feed, verbose_name="采集来源", on_delete=models.CASCADE, related_name="batches")
    kind = models.CharField("类型", max_length=12, choices=[("seed", "初始采样"), ("trial", "试运行"), ("cycle", "采集周期")])
    created_at = models.DateTimeField("采集时间", default=timezone.now)
    cursor = models.PositiveIntegerField("周期进度", default=0)

    class Meta:
        verbose_name = verbose_name_plural = "采集批次"
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.feed} · #{self.pk}"


class Quote(models.Model):
    batch = models.ForeignKey(Batch, verbose_name="采集批次", on_delete=models.CASCADE, related_name="quotes")
    product = models.ForeignKey("catalog.Product", verbose_name="商品", on_delete=models.CASCADE)
    amount = models.DecimalField("原币报价", max_digits=10, decimal_places=2, null=True)
    sampled_at = models.DateTimeField("来源报价时间")
    note = models.CharField("报价说明", max_length=120, blank=True)

    class Meta:
        verbose_name = verbose_name_plural = "报价快照"
        constraints = [models.UniqueConstraint(fields=["batch", "product"], name="ops_batch_product")]

    def __str__(self):
        return f"{self.product} · #{self.batch_id}"


class OrderCase(models.Model):
    number = models.CharField("订单号", max_length=24, unique=True)
    sale = models.OneToOneField("SaleOrder", verbose_name="原商城订单", null=True, blank=True, editable=False,
                                related_name="stock_case", on_delete=models.PROTECT)
    product = models.ForeignKey("catalog.Product", verbose_name="商品", on_delete=models.PROTECT, null=True)
    customer = models.ForeignKey("catalog.MemberProfile", verbose_name="会员", on_delete=models.PROTECT, null=True)
    amount = models.DecimalField("订单金额", max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    issue = models.CharField("异常类型", max_length=12, choices=[("stock", "已付待入库"), ("check", "付款待核实"), ("refund", "退款待核对")])
    closed = models.BooleanField("已结单", default=False)
    # Original display snapshots are retained for rows which cannot be linked during upgrade.
    item = models.CharField(max_length=100, editable=False)
    payment = models.CharField(max_length=64, editable=False)
    inventory = models.CharField(max_length=64, editable=False)
    events = models.JSONField(default=list, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "异常订单"

    def __str__(self):
        return self.number


class OrderEntry(models.Model):
    order = models.ForeignKey(OrderCase, verbose_name="订单", related_name="entries", on_delete=models.CASCADE)
    kind = models.CharField("记录类型", max_length=12, choices=[("order", "订单事件"), ("payment", "付款回执"), ("stock", "库存回执")])
    reference = models.CharField("凭证编号", max_length=80, blank=True)
    detail = models.CharField("处理结果", max_length=200)
    recorded_at = models.DateTimeField("业务时间", default=timezone.now)

    class Meta:
        verbose_name = verbose_name_plural = "订单流水与回执"
        ordering = ["recorded_at", "pk"]

    def __str__(self):
        return self.reference or self.detail


class MemberAccount(Versioned):
    customer = models.OneToOneField("catalog.MemberProfile", verbose_name="会员", on_delete=models.PROTECT, related_name="operations_account")
    balance = models.DecimalField("账户余额", max_digits=10, decimal_places=2, default=0)

    class Meta:
        verbose_name = verbose_name_plural = "会员账户"

    def __str__(self):
        return str(self.customer)


class Holding(models.Model):
    customer = models.ForeignKey("catalog.MemberProfile", verbose_name="会员", on_delete=models.PROTECT, related_name="holdings")
    product = models.ForeignKey("catalog.Product", verbose_name="商品", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField("持有数量")

    class Meta:
        verbose_name = verbose_name_plural = "会员库存"
        constraints = [models.UniqueConstraint(fields=["customer", "product"], name="ops_customer_product")]

    def __str__(self):
        return f"{self.customer} · {self.product}"


class Application(Versioned):
    name = models.CharField("应用名称", max_length=80, unique=True)
    scope = models.CharField("授权范围", max_length=80)
    key_prefix = models.CharField("凭据前缀", max_length=24, blank=True)
    key_digest = models.CharField(max_length=64, blank=True, editable=False)
    events = models.JSONField(default=list, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "接入应用"

    def __str__(self):
        return self.name


class ApplicationEvent(models.Model):
    application = models.ForeignKey(Application, verbose_name="应用", related_name="logs", on_delete=models.CASCADE)
    recorded_at = models.DateTimeField("操作时间", default=timezone.now)
    operator = models.CharField("操作人", max_length=150)
    result = models.CharField("结果", max_length=200)

    class Meta:
        verbose_name = verbose_name_plural = "应用操作记录"
        ordering = ["-recorded_at", "-pk"]

    def __str__(self):
        return self.result


class Review(Versioned):
    number = models.CharField("申请号", max_length=24, unique=True)
    customer = models.ForeignKey("catalog.MemberProfile", verbose_name="申请会员", null=True, on_delete=models.PROTECT)
    order = models.ForeignKey(OrderCase, verbose_name="关联订单", blank=True, null=True, on_delete=models.SET_NULL)
    status = models.CharField("审核状态", max_length=12, default="pending", choices=[
        ("pending", "待审核"), ("followup", "待补充资料"), ("reviewed", "已完成核对")])
    # Imported snapshots preserve the last known evidence for unlinked legacy reviews.
    member = models.CharField(max_length=64, editable=False)
    balance = models.DecimalField(max_digits=10, decimal_places=2, default=0, editable=False)
    inventory = models.PositiveIntegerField(default=0, editable=False)
    open_orders = models.PositiveIntegerField(default=0, editable=False)
    history = models.JSONField(default=list, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "注销审核申请"

    def __str__(self):
        return self.number

    def evidence(self):
        if not self.customer_id:
            return self.balance, self.inventory, self.open_orders
        account = MemberAccount.objects.filter(customer_id=self.customer_id).first()
        held = Holding.objects.filter(customer_id=self.customer_id).aggregate(total=models.Sum("quantity"))["total"] or 0
        unsettled = OrderCase.objects.filter(customer_id=self.customer_id, closed=False, sale__isnull=True).count()
        unsettled += SaleOrder.objects.filter(account__customer_id=self.customer_id,
                                              state__in=(SaleOrder.State.UNPAID, SaleOrder.State.PAID)).count()
        return account.balance if account else None, held, unsettled


class ReviewDecision(models.Model):
    review = models.ForeignKey(Review, verbose_name="申请", related_name="decisions", on_delete=models.CASCADE)
    recorded_at = models.DateTimeField("审核时间", default=timezone.now)
    operator = models.CharField("审核人", max_length=150)
    result = models.CharField("结论", max_length=64)
    note = models.TextField("处理意见")

    class Meta:
        verbose_name = verbose_name_plural = "审核记录"
        ordering = ["-recorded_at", "-pk"]

    def __str__(self):
        return f"{self.review} · {self.result}"


class PaymentChannel(models.Model):
    code = models.SlugField("渠道编号", unique=True)
    name = models.CharField("渠道名称", max_length=80)
    enabled = models.BooleanField("接受新订单", default=True)

    class Meta:
        verbose_name = verbose_name_plural = "支付渠道"

    def __str__(self):
        return self.name


class SiteOrder(models.Model):
    site = models.ForeignKey(DemoSite, verbose_name="下单站点", null=True, blank=True, on_delete=models.PROTECT)
    site_group = models.ForeignKey(SiteGroup, verbose_name="下单时分组", null=True, editable=False, on_delete=models.PROTECT)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self._state.adding:
            self.site_group_id = DemoSite.objects.values_list("group_id", flat=True).get(pk=self.site_id) if self.site_id else None
        return super().save(*args, **kwargs)


class TopUp(SiteOrder):
    number = models.CharField("充值单号", max_length=40, unique=True)
    account = models.ForeignKey(MemberAccount, verbose_name="会员账户", related_name="topups", on_delete=models.PROTECT)
    channel = models.ForeignKey(PaymentChannel, verbose_name="收款渠道", related_name="topups", on_delete=models.PROTECT)
    amount = models.DecimalField("应收金额（元）", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    created_at = models.DateTimeField("下单时间", default=timezone.now, editable=False)
    credited_at = models.DateTimeField("入账时间", null=True, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "充值订单"
        ordering = ["-created_at", "-pk"]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="ops_topup_positive")]

    def __str__(self):
        return self.number


class PaymentReceipt(models.Model):
    class Result(models.TextChoices):
        PENDING = "pending", "待核对"
        CREDITED = "credited", "已入账"
        AMOUNT = "amount", "金额不符"
        CHANNEL = "channel", "渠道不符"
        UNCONFIRMED = "unconfirmed", "渠道未确认收款"
        DUPLICATE = "duplicate", "订单已入账"

    order = models.ForeignKey(TopUp, verbose_name="充值订单", related_name="receipts", on_delete=models.PROTECT)
    channel = models.ForeignKey(PaymentChannel, verbose_name="回执渠道", on_delete=models.PROTECT)
    reference = models.CharField("渠道回执编号", max_length=64)
    amount = models.DecimalField("实收金额（元）", max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    confirmed = models.BooleanField("渠道已确认收款", default=True)
    received_at = models.DateTimeField("接收时间", default=timezone.now, editable=False)
    result = models.CharField("核对结果", max_length=16, choices=Result.choices, default=Result.PENDING, editable=False)
    processed_at = models.DateTimeField("核对时间", null=True, editable=False)
    operator = models.CharField("核对人", max_length=150, blank=True, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "支付回执"
        ordering = ["-received_at", "-pk"]
        permissions = [("reconcile_paymentreceipt", "可核对支付回执并入账"),
                       ("confirm_paymentreceipt", "可追加渠道确认凭据并入账")]
        constraints = [
            models.UniqueConstraint(fields=["channel", "reference"], name="ops_receipt_channel_ref"),
            models.UniqueConstraint(fields=["order"], condition=models.Q(result="credited"), name="ops_one_credit_per_order"),
            models.CheckConstraint(condition=models.Q(amount__gte=0), name="ops_paid_nonnegative"),
        ]

    def __str__(self):
        return self.reference


class PaymentReceiptEvent(models.Model):
    """The channel's later confirmation supplements, rather than replaces, its first evidence."""

    receipt = models.OneToOneField(PaymentReceipt, verbose_name="原支付回执", related_name="confirmation",
                                  on_delete=models.PROTECT)
    channel = models.ForeignKey(PaymentChannel, verbose_name="确认渠道", on_delete=models.PROTECT)
    amount = models.DecimalField("确认实收金额（元）", max_digits=10, decimal_places=2)
    evidence_reference = models.CharField("补充凭据编号", max_length=80)
    note = models.CharField("确认或更正说明", max_length=200)
    previous_result = models.CharField("追加前核对结果", max_length=16, choices=PaymentReceipt.Result.choices)
    previous_processed_at = models.DateTimeField("原核对时间", null=True)
    previous_operator = models.CharField("原核对人", max_length=150, blank=True)
    result = models.CharField("本次核对结果", max_length=16, choices=PaymentReceipt.Result.choices)
    operator = models.CharField("确认人", max_length=150)
    recorded_at = models.DateTimeField("追加时间", default=timezone.now)

    class Meta:
        verbose_name = verbose_name_plural = "回执确认事件"
        ordering = ["-recorded_at", "-pk"]
        default_permissions = ("view",)
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="ops_confirmation_positive")]

    def __str__(self):
        return f"{self.receipt} · {self.evidence_reference}"


class BalanceEntry(models.Model):
    account = models.ForeignKey(MemberAccount, verbose_name="会员账户", related_name="balance_entries", on_delete=models.PROTECT)
    receipt = models.OneToOneField(PaymentReceipt, verbose_name="支付回执", null=True, blank=True, on_delete=models.PROTECT)
    sale = models.OneToOneField("SaleOrder", verbose_name="商城订单", null=True, blank=True,
                                related_name="debit", on_delete=models.PROTECT)
    redemption = models.OneToOneField("VoucherRedemption", verbose_name="兑换记录", null=True, blank=True,
                                      related_name="credit", on_delete=models.PROTECT)
    refund = models.OneToOneField("SaleRefund", verbose_name="销售退款回执", null=True, blank=True,
                                 related_name="credit", on_delete=models.PROTECT)
    before = models.DecimalField("变更前余额", max_digits=10, decimal_places=2)
    after = models.DecimalField("变更后余额", max_digits=10, decimal_places=2)
    reason = models.CharField("变更原因", max_length=100)
    operator = models.CharField("经办人", max_length=150)
    recorded_at = models.DateTimeField("记账时间", default=timezone.now)

    class Meta:
        verbose_name = verbose_name_plural = "余额流水"
        ordering = ["-recorded_at", "-pk"]
        constraints = [models.CheckConstraint(
            condition=~(models.Q(receipt__isnull=False, sale__isnull=False) |
                        models.Q(receipt__isnull=False, redemption__isnull=False) |
                        models.Q(sale__isnull=False, redemption__isnull=False) |
                        (models.Q(refund__isnull=False) & (
                            models.Q(receipt__isnull=False) | models.Q(sale__isnull=False) |
                            models.Q(redemption__isnull=False)))),
            name="ops_balance_single_origin")]

    def __str__(self):
        return f"{self.account} · {self.reason}"


class SaleOrder(SiteOrder):
    class State(models.TextChoices):
        UNPAID = "unpaid", "待付款"
        PAID = "paid", "已付款待发货"
        DELIVERED = "delivered", "已发货"
        CANCELLED = "cancelled", "已取消"
        REFUNDED = "refunded", "未发货已退款"
        RETURNED = "returned", "已退货退款"

    number = models.CharField("商城单号", max_length=40, unique=True)
    account = models.ForeignKey(MemberAccount, verbose_name="付款账户", on_delete=models.PROTECT)
    product = models.ForeignKey(Product, verbose_name="商品", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField("购买数量", default=1, validators=[MinValueValidator(1)])
    product_name = models.CharField("下单时商品名称", max_length=120, editable=False)
    sku = models.CharField("下单时 SKU", max_length=40, editable=False)
    unit_price = models.DecimalField("成交单价（元）", max_digits=10, decimal_places=2, editable=False)
    total = models.DecimalField("订单金额（元）", max_digits=10, decimal_places=2, editable=False)
    state = models.CharField("状态", max_length=12, choices=State.choices, default=State.UNPAID, editable=False)
    created_at = models.DateTimeField("下单时间", default=timezone.now, editable=False)
    cancelled_at = models.DateTimeField("取消时间", null=True, editable=False)
    cancelled_by = models.CharField("取消人", max_length=150, blank=True, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "商城订单"
        ordering = ["-created_at", "-pk"]
        permissions = [("pay_saleorder", "可从会员余额支付商城订单"), ("deliver_saleorder", "可发放商城订单商品"),
                       ("cancel_saleorder", "可取消未付款商城订单"), ("refund_saleorder", "可办理销售全额退款与退货")]
        constraints = [models.CheckConstraint(condition=models.Q(quantity__gt=0, unit_price__gt=0, total__gt=0),
                                              name="ops_sale_positive")]

    def clean(self):
        if not self._state.adding or not self.product_id or not self.quantity:
            return
        product = Product.objects.filter(pk=self.product_id, status=Product.Status.ACTIVE, price__gt=0).first()
        if product is None:
            raise ValidationError({"product": "请选择已上架且有售价的商品。"})
        if self.quantity > product.stock:
            raise ValidationError({"quantity": f"当前可售库存为 {product.stock} 件。"})
        total = product.price * self.quantity
        if total > Decimal("99999999.99"):
            raise ValidationError({"quantity": "订单金额超过上限，请减少数量。"})
        self.product_name, self.sku = product.name, product.sku
        self.unit_price, self.total = product.price, total

    def save(self, *args, **kwargs):
        if self._state.adding:
            self.clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.number


class SaleDelivery(models.Model):
    order = models.OneToOneField(SaleOrder, verbose_name="商城订单", related_name="delivery", on_delete=models.PROTECT)
    stock_before = models.PositiveIntegerField("发货前商品库存")
    stock_after = models.PositiveIntegerField("发货后商品库存")
    held_before = models.PositiveIntegerField("发货前会员持有量")
    held_after = models.PositiveIntegerField("发货后会员持有量")
    operator = models.CharField("发货人", max_length=150)
    recorded_at = models.DateTimeField("发货时间", default=timezone.now)

    class Meta:
        verbose_name = verbose_name_plural = "商城发货记录"
        ordering = ["-recorded_at", "-pk"]

    def __str__(self):
        return str(self.order)


class SaleRefund(models.Model):
    class Kind(models.TextChoices):
        REFUND = "refund", "未发货退款"
        RETURN = "return", "退货退款"

    order = models.OneToOneField(SaleOrder, verbose_name="原商城订单", related_name="refund", on_delete=models.PROTECT)
    kind = models.CharField("退款类型", max_length=8, choices=Kind.choices)
    amount = models.DecimalField("退回会员余额（元）", max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField("退回商品数量", default=0)
    stock_before = models.PositiveIntegerField("退货前商品库存", null=True)
    stock_after = models.PositiveIntegerField("退货后商品库存", null=True)
    held_before = models.PositiveIntegerField("退货前会员持有量", null=True)
    held_after = models.PositiveIntegerField("退货后会员持有量", null=True)
    reason = models.CharField("退款原因", max_length=200)
    operator = models.CharField("经办人", max_length=150)
    recorded_at = models.DateTimeField("退款时间", default=timezone.now)

    class Meta:
        verbose_name = verbose_name_plural = "销售退款与退货回执"
        ordering = ["-recorded_at", "-pk"]
        default_permissions = ("view",)
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="ops_refund_positive"),
            models.CheckConstraint(condition=(
                models.Q(kind="refund", quantity=0, stock_before__isnull=True, stock_after__isnull=True,
                         held_before__isnull=True, held_after__isnull=True) |
                models.Q(kind="return", quantity__gt=0, stock_before__isnull=False, stock_after__isnull=False,
                         held_before__isnull=False, held_after__isnull=False,
                         stock_after=models.F("stock_before") + models.F("quantity"),
                         held_before=models.F("held_after") + models.F("quantity"))
            ), name="ops_refund_stock_evidence"),
        ]

    def __str__(self):
        return f"{self.order} · {self.get_kind_display()}"


class VoucherBatch(Versioned):
    number = models.CharField("发码批次号", max_length=40, unique=True)
    amount = models.DecimalField("单码面额（元）", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    quantity = models.PositiveSmallIntegerField("发码数量", validators=[MinValueValidator(1), MaxValueValidator(1000)],
                                               help_text="每批可生成 1 至 1000 个兑换码。")
    issued_at = models.DateTimeField("发码时间", null=True, editable=False)
    issued_by = models.CharField("发码人", max_length=150, blank=True, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "兑换码批次"
        ordering = ["-pk"]
        permissions = [("issue_voucherbatch", "可批量生成兑换码")]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0, quantity__range=(1, 1000)),
                                              name="ops_voucher_batch_valid")]

    def __str__(self):
        return self.number


class Voucher(models.Model):
    batch = models.ForeignKey(VoucherBatch, verbose_name="发码批次", related_name="vouchers", on_delete=models.PROTECT)
    sequence = models.PositiveSmallIntegerField("批内序号")
    code = models.CharField("兑换码", max_length=32, unique=True)
    redeemed_at = models.DateTimeField("核销时间", null=True, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "兑换码"
        ordering = ["-batch_id", "sequence"]
        constraints = [models.UniqueConstraint(fields=["batch", "sequence"], name="ops_voucher_sequence")]

    def __str__(self):
        return f"{self.batch} / {self.sequence:03d}"


class VoucherRedemption(models.Model):
    voucher = models.OneToOneField(Voucher, verbose_name="已核销码", related_name="redemption", on_delete=models.PROTECT)
    account = models.ForeignKey(MemberAccount, verbose_name="到账账户", on_delete=models.PROTECT)
    amount = models.DecimalField("到账金额（元）", max_digits=10, decimal_places=2)
    recorded_at = models.DateTimeField("兑换时间", default=timezone.now)
    operator = models.CharField("经办人", max_length=150)

    class Meta:
        verbose_name = verbose_name_plural = "兑换记录"
        ordering = ["-recorded_at", "-pk"]

    def __str__(self):
        return str(self.voucher)


class Promoter(Versioned):
    member = models.OneToOneField("catalog.MemberProfile", verbose_name="推广会员", on_delete=models.PROTECT)
    code = models.SlugField("邀请码", max_length=32, unique=True)
    rate = models.DecimalField("充值返佣比例（%）", max_digits=5, decimal_places=2,
                               validators=[MinValueValidator(0), MaxValueValidator(100)])
    available = models.DecimalField("可提现余额（元）", max_digits=12, decimal_places=2, default=0, editable=False)
    frozen = models.DecimalField("冻结余额（元）", max_digits=12, decimal_places=2, default=0, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "推广账户"
        constraints = [
            models.CheckConstraint(condition=models.Q(rate__range=(0, 100)), name="ops_promo_rate"),
            models.CheckConstraint(condition=models.Q(available__gte=0, frozen__gte=0), name="ops_promo_balance"),
        ]

    def __str__(self):
        return f"{self.member} · {self.code}"


class Referral(models.Model):
    promoter = models.ForeignKey(Promoter, verbose_name="推广账户", on_delete=models.PROTECT)
    invitee = models.OneToOneField("catalog.MemberProfile", verbose_name="受邀会员", on_delete=models.PROTECT)
    bound_at = models.DateTimeField("绑定时间", default=timezone.now, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "推广关系"

    def clean(self):
        if self.invitee_id and self.promoter_id and Promoter.objects.filter(pk=self.promoter_id, member_id=self.invitee_id).exists():
            raise ValidationError({"invitee": "推广人不能邀请自己。"})

    def __str__(self):
        return f"{self.promoter} → {self.invitee}"


class Commission(models.Model):
    order = models.OneToOneField(TopUp, verbose_name="来源充值订单", on_delete=models.PROTECT)
    referral = models.ForeignKey(Referral, verbose_name="推广关系", on_delete=models.PROTECT)
    base = models.DecimalField("入账金额（元）", max_digits=10, decimal_places=2)
    rate = models.DecimalField("入账时返佣比例（%）", max_digits=5, decimal_places=2)
    amount = models.DecimalField("佣金（元）", max_digits=10, decimal_places=2)
    earned_at = models.DateTimeField("产生时间", default=timezone.now)
    settled_at = models.DateTimeField("结算时间", null=True)
    settled_by = models.CharField("结算人", max_length=150, blank=True)

    class Meta:
        verbose_name = verbose_name_plural = "推广佣金"
        permissions = [("settle_commission", "可结算推广佣金")]
        ordering = ["-earned_at", "-pk"]

    def __str__(self):
        return f"{self.order} · {self.amount} 元"


class Withdrawal(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "草稿"
        PENDING = "pending", "待审核"
        APPROVED = "approved", "待打款"
        REJECTED = "rejected", "已驳回"
        PAID = "paid", "已登记打款"

    number = models.CharField("提现单号", max_length=40, unique=True)
    promoter = models.ForeignKey(Promoter, verbose_name="推广账户", on_delete=models.PROTECT)
    amount = models.DecimalField("提现金额（元）", max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal(".01"))])
    status = models.CharField("状态", max_length=12, choices=Status.choices, default=Status.DRAFT, editable=False)
    submitted_at = models.DateTimeField("提交时间", null=True, editable=False)
    submitted_by = models.CharField("提交人", max_length=150, blank=True, editable=False)
    reviewed_at = models.DateTimeField("审核时间", null=True, editable=False)
    reviewed_by = models.CharField("审核人", max_length=150, blank=True, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "代理提现单"
        ordering = ["-pk"]
        permissions = [("submit_withdrawal", "可提交代理提现"), ("review_withdrawal", "可审核代理提现")]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="ops_withdraw_positive")]

    def __str__(self):
        return self.number


class PayoutReceipt(models.Model):
    withdrawal = models.OneToOneField(Withdrawal, verbose_name="提现单", on_delete=models.PROTECT)
    reference = models.CharField("打款凭证号", max_length=64, unique=True)
    recorded_at = models.DateTimeField("登记时间", default=timezone.now, editable=False)
    operator = models.CharField("登记人", max_length=150, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "代理打款凭证"

    def __str__(self):
        return self.reference


class AgentMovement(models.Model):
    class Kind(models.TextChoices):
        SETTLE = "settle", "佣金结算"
        HOLD = "hold", "提现冻结"
        RELEASE = "release", "驳回解冻"
        PAY = "pay", "打款扣减"

    promoter = models.ForeignKey(Promoter, verbose_name="推广账户", on_delete=models.PROTECT)
    kind = models.CharField("变动原因", max_length=10, choices=Kind.choices)
    commission = models.OneToOneField(Commission, verbose_name="来源佣金", null=True, on_delete=models.PROTECT)
    withdrawal = models.ForeignKey(Withdrawal, verbose_name="来源提现单", null=True, on_delete=models.PROTECT)
    available_before = models.DecimalField("变动前可用", max_digits=12, decimal_places=2)
    available_after = models.DecimalField("变动后可用", max_digits=12, decimal_places=2)
    frozen_before = models.DecimalField("变动前冻结", max_digits=12, decimal_places=2)
    frozen_after = models.DecimalField("变动后冻结", max_digits=12, decimal_places=2)
    operator = models.CharField("经办人", max_length=150)
    recorded_at = models.DateTimeField("记账时间", default=timezone.now)

    class Meta:
        verbose_name = verbose_name_plural = "代理余额流水"
        ordering = ["-recorded_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["withdrawal", "kind"], name="ops_withdraw_movement"),
            models.CheckConstraint(condition=(
                models.Q(kind="settle", commission__isnull=False, withdrawal__isnull=True) |
                models.Q(kind__in=["hold", "release", "pay"], commission__isnull=True, withdrawal__isnull=False)
            ), name="ops_agent_movement_origin"),
        ]

    def __str__(self):
        return f"{self.promoter} · {self.get_kind_display()}"


class BusinessReport(models.Model):
    class Period(models.TextChoices):
        DAY = "day", "日报"
        MONTH = "month", "月报"

    period = models.CharField("报表类型", max_length=8, choices=Period.choices)
    start = models.DateField("期间起始日")
    generated_at = models.DateTimeField("最近生成时间", default=timezone.now, editable=False)
    generated_by = models.CharField("经办人", max_length=150, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "经营日报与月报"
        ordering = ["-start", "period"]
        constraints = [models.UniqueConstraint(fields=["period", "start"], name="ops_report_period")]
        permissions = [("refresh_businessreport", "可按最新流水重算经营报表")]

    def __str__(self):
        period = self.start.strftime("%Y-%m") if self.period == self.Period.MONTH else self.start.isoformat()
        return f"{period} {self.get_period_display()}"


class ReportLine(models.Model):
    report = models.ForeignKey(BusinessReport, verbose_name="经营报表", related_name="lines", on_delete=models.CASCADE)
    site = models.ForeignKey(DemoSite, verbose_name="下单站点", null=True, on_delete=models.PROTECT)
    site_group = models.ForeignKey(SiteGroup, verbose_name="下单时分组", null=True, on_delete=models.PROTECT)
    topup_count = models.PositiveIntegerField("充值入账笔数", default=0)
    topup_amount = models.DecimalField("充值入账（元）", max_digits=18, decimal_places=2, default=0)
    order_count = models.PositiveIntegerField("商城下单数", default=0)
    paid_count = models.PositiveIntegerField("商城付款笔数", default=0)
    paid_amount = models.DecimalField("商城实付（元）", max_digits=18, decimal_places=2, default=0)
    delivery_count = models.PositiveIntegerField("发货单数", default=0)
    cancel_count = models.PositiveIntegerField("取消单数", default=0)
    refund_count = models.PositiveIntegerField("退款笔数", default=0)
    refund_amount = models.DecimalField("商城退款（元）", max_digits=18, decimal_places=2, default=0)
    return_count = models.PositiveIntegerField("退货入库单数", default=0)
    net_sales_amount = models.DecimalField("商城净收（元）", max_digits=18, decimal_places=2, default=0)

    class Meta:
        verbose_name = verbose_name_plural = "分站经营明细"
        ordering = ["-report__start", "site_group__name", "site__name"]
        constraints = [
            models.UniqueConstraint(fields=["report", "site_group", "site"], name="ops_report_group_site"),
            models.UniqueConstraint(fields=["report", "site"], condition=models.Q(site_group__isnull=True),
                                    name="ops_report_ungrouped_site"),
            models.UniqueConstraint(fields=["report"], condition=models.Q(site__isnull=True), name="ops_report_unknown_site"),
            models.CheckConstraint(condition=models.Q(site__isnull=False) | models.Q(site_group__isnull=True),
                                   name="ops_report_site_group"),
        ]

    def __str__(self):
        return f"{self.report} · {self.site or '未记录站点'}"
