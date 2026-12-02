"""Explicit permissions for disposable local-demo accounts, never existing staff."""

ROLE_LABELS = {"reader": "只读", "operator": "操作", "approver": "审批"}

# Keep this list explicit: adding another app/model must not silently expose it.
VIEW_MODELS = {
    "catalog": (
        "category", "tag", "product", "productvariant", "memberprofile",
        "productcollection", "collectionstage", "contentnote",
    ),
    "operations": (
        "sitegroup", "demosite", "memberaccount", "holding", "paymentchannel",
        "topup", "paymentreceipt", "paymentreceiptevent", "balanceentry",
        "saleorder", "saledelivery", "salerefund", "ordercase", "orderentry",
        "voucherbatch", "voucher", "voucherredemption", "promoter", "referral",
        "commission", "withdrawal", "payoutreceipt", "agentmovement",
        "businessreport", "reportline",
    ),
}
VIEW_PERMISSIONS = frozenset(
    f"{app}.view_{model}" for app, models in VIEW_MODELS.items() for model in models
)

ROLE_PERMISSIONS = {
    "reader": VIEW_PERMISSIONS,
    "operator": VIEW_PERMISSIONS | frozenset({
        "catalog.add_product", "catalog.change_product",
        "catalog.add_category", "catalog.change_category",
        "catalog.add_tag", "catalog.change_tag",
        "catalog.add_memberprofile", "catalog.change_memberprofile",
        "catalog.add_productvariant", "catalog.change_productvariant", "catalog.delete_productvariant",
        *(f"catalog.{action}_{model}" for action in ("add", "change", "delete")
          for model in ("productcollection", "collectionstage", "contentnote")),
        "operations.add_topup", "operations.add_paymentreceipt", "operations.add_saleorder",
        "operations.pay_saleorder", "operations.deliver_saleorder", "operations.cancel_saleorder",
        "operations.add_withdrawal", "operations.submit_withdrawal", "operations.add_payoutreceipt",
    }),
    "approver": VIEW_PERMISSIONS | frozenset({
        "catalog.approve_product",
        "operations.reconcile_paymentreceipt", "operations.confirm_paymentreceipt",
        "operations.refund_saleorder", "operations.settle_commission",
        "operations.review_withdrawal", "operations.refresh_businessreport",
    }),
}
