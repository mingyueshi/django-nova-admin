from django import forms
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404
from django.urls import reverse

from .common import StaleEdit, admin_page, page, save_revision, saved
from .models import OrderCase, Review, ReviewDecision


@admin_page("cases")
def cases(request, pk=None):
    orders = OrderCase.objects.select_related("product", "customer", "sale__debit", "sale__refund").order_by("number")
    queue = orders.filter(closed=False)
    issue = request.GET.get("issue", "")
    if issue:
        queue = queue.filter(issue=issue)
    case = get_object_or_404(orders, pk=pk) if pk else queue.first()
    case_items = [{
        "label": row.number, "current": row == case,
        "description": f"{row.get_issue_display()} · {row.sale.product_name if row.sale_id else row.product or row.item}",
        "url": reverse("operations:case", args=[row.pk], query=request.GET),
    } for row in queue] if case else []
    return page(request, "cases", "异常订单核对", "cases", case_items=case_items, case=case,
                entries=case.entries.all() if case else (),
                payment=case.entries.filter(kind="payment").last() if case else None,
                stock=case.entries.filter(kind="stock").last() if case else None,
                issue=issue, choices=OrderCase._meta.get_field("issue").choices)


class ReviewForm(forms.Form):
    decision = forms.ChoiceField(label="审核结论", choices=[("followup", "要求补充资料"), ("reviewed", "完成核对")])
    note = forms.CharField(label="处理意见", max_length=300, strip=True, widget=forms.Textarea(attrs={"rows": 3}))


@admin_page("reviews", write=True)
def reviews(request, pk=None):
    queue = Review.objects.select_related("customer", "order").order_by("number")
    review = get_object_or_404(queue, pk=pk) if pk else queue.first()
    form = ReviewForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and not pk:
        return HttpResponseBadRequest("请选择申请。")
    if request.method == "POST" and form.is_valid():
        decision = form.cleaned_data["decision"]
        if review.status == "reviewed":
            raise StaleEdit
        with transaction.atomic():
            save_revision(request, review, status=decision)
            balance, held, unsettled = review.evidence()
            if decision == "reviewed" and (not review.customer_id or balance is None):
                form.add_error("decision", "请先关联会员并核对账户余额。")
            elif decision == "reviewed" and (balance or held or unsettled):
                form.add_error("decision", "仍有未结事项，请先记录所需补充的资料。")
            else:
                ReviewDecision.objects.create(review=review, operator=request.user.get_username(),
                                              result=dict(form.fields["decision"].choices)[decision],
                                              note=form.cleaned_data["note"])
                return saved(request, "review", "审核意见已登记。", review.pk)
            transaction.set_rollback(True)
    balance, inventory, open_orders = review.evidence() if review else (None, 0, 0)
    review_items = [{
        "label": f"{row.number} · {row.customer or row.member}", "description": row.get_status_display(),
        "current": row == review, "url": reverse("operations:review", args=[row.pk]),
    } for row in queue]
    events = [{"at": entry.recorded_at, "actor": entry.operator, "title": entry.result, "detail": entry.note}
              for entry in review.decisions.all()] if review else []
    return page(request, "reviews", "人工审核", "reviews", review_items=review_items, review_events=events,
                review=review, form=form,
                balance=balance, inventory=inventory, open_orders=open_orders,
                revision=request.POST.get("revision", review.revision if review else ""))
