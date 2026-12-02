from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.db.models import Count, F, Sum
from django.utils import timezone

from .models import BusinessReport, ReportLine, SaleOrder, SaleRefund, TopUp


@dataclass(frozen=True)
class Event:
    label: str
    model: type
    timestamp: str
    count: str
    amount: str = ""
    amount_source: object = None
    conditions: dict = field(default_factory=dict)


EVENTS = (
    Event("充值入账", TopUp, "credited_at", "topup_count", "topup_amount", "amount"),
    Event("商城下单", SaleOrder, "created_at", "order_count"),
    Event("商城付款", SaleOrder, "debit__recorded_at", "paid_count", "paid_amount", F("debit__before") - F("debit__after")),
    Event("商城发货", SaleOrder, "delivery__recorded_at", "delivery_count"),
    Event("商城取消", SaleOrder, "cancelled_at", "cancel_count"),
    Event("商城退款", SaleOrder, "refund__recorded_at", "refund_count", "refund_amount", "refund__amount"),
    Event("退货入库", SaleOrder, "refund__recorded_at", "return_count", conditions={"refund__kind": SaleRefund.Kind.RETURN}),
)
METRICS = (*tuple(field for event in EVENTS for field in (event.count, event.amount) if field), "net_sales_amount")


def report_bounds(report):
    start = report.start
    if report.period == BusinessReport.Period.MONTH:
        end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    else:
        end = start + timedelta(days=1)
    tz = timezone.get_default_timezone()
    return datetime.combine(start, time.min, tz), datetime.combine(end, time.min, tz)


def event_window(event, bounds):
    start, end = bounds
    return {event.timestamp + "__gte": start, event.timestamp + "__lt": end, **event.conditions}


@transaction.atomic
def refresh_report(pk, operator):
    # First acquire the write lock. All aggregates see the same SQLite posting state.
    BusinessReport.objects.filter(pk=pk).update(generated_at=timezone.now(), generated_by=operator)
    report = BusinessReport.objects.get(pk=pk)
    bounds = report_bounds(report)
    rows = defaultdict(dict)
    for event in EVENTS:
        totals = {event.count: Count("pk")}
        if event.amount:
            totals[event.amount] = Sum(event.amount_source)
        groups = (event.model.objects.filter(**event_window(event, bounds)).order_by()
                  .values("site_id", "site_group_id").annotate(**totals))
        for group in groups:
            rows[group.pop("site_id"), group.pop("site_group_id")].update(group)
    retained = []
    for (site_id, group_id), values in rows.items():
        values["net_sales_amount"] = values.get("paid_amount", 0) - values.get("refund_amount", 0)
        line, _ = ReportLine.objects.update_or_create(
            report=report, site_id=site_id, site_group_id=group_id,
            defaults={metric: values.get(metric, 0) for metric in METRICS})
        retained.append(line.pk)
    report.lines.exclude(pk__in=retained).delete()
    return report
