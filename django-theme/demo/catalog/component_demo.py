"""Real Django controls with bounded, session-local replenishment previews."""
from datetime import datetime, time, timedelta
from decimal import Decimal

from django import forms
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseNotAllowed, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone


MAX_ATTACHMENT_BYTES = 8192
ITEMS = ((1, "Halo 无线键盘"), (2, "Grid 桌面收纳盒"), (3, "Note 桌面便笺"))
PRIORITIES = (("normal", "常规补货"), ("urgent", "加急补货"))
ACTIONS = (("preview", "生成演练回执"), ("validate", "核对申请"), ("busy-preview", "忙碌态提交"))


class ReplenishmentPreviewForm(forms.Form):
    intent = forms.CharField(initial="replenishment-preview-v1", disabled=True, widget=forms.HiddenInput)
    title = forms.CharField(label="申请名称", max_length=60,
                           help_text="<strong>演练用途：</strong>填写便于核对的补货主题，不会创建采购单。")
    item = forms.TypedChoiceField(label="补货样品", choices=ITEMS, coerce=int)
    quantity = forms.IntegerField(label="申请数量", min_value=1, max_value=50)
    unit_price = forms.DecimalField(label="预算单价（元）", min_value=Decimal("0.01"),
                                    max_value=Decimal("9999.99"), max_digits=6, decimal_places=2)
    password = forms.CharField(label="演练口令", required=False, min_length=8, max_length=64,
                               widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
                               help_text="仅演示遮蔽输入，请勿填写真实账号密码；不会保存或回显。")
    notes = forms.CharField(label="补货说明", required=False, max_length=400,
                            widget=forms.Textarea(attrs={"rows": 3}))
    priority = forms.ChoiceField(label="处理优先级", choices=PRIORITIES, widget=forms.RadioSelect,
                                 help_text="加急申请每次最多 10 件。")
    notify = forms.BooleanField(label="希望收到演练通知", required=False,
                                 help_text="这里只记录选择，不发送消息。")
    delivery_date = forms.DateField(label="计划到货日期", input_formats=["%Y-%m-%d"],
                                    widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    contact_time = forms.TimeField(label="方便联系时间", input_formats=["%H:%M"],
                                  widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}))
    appointment = forms.DateTimeField(label="提货预约", input_formats=["%Y-%m-%dT%H:%M"],
                                       widget=forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}))
    attachment = forms.FileField(label="补充说明文件", required=False,
                                 widget=forms.FileInput(attrs={"accept": ".txt,text/plain"}),
                                 help_text="可选 UTF-8 纯文本，最多 8 KiB；仅记录大小和类型，不保存文件内容或原文件名。")
    warehouse = forms.CharField(label="固定演示仓库", initial="杭州演示仓", disabled=True,
                                 help_text="由服务端固定；修改提交值不会改变仓库。")

    def clean_attachment(self):
        uploaded = self.cleaned_data.get("attachment")
        if uploaded is None:
            return None
        if uploaded.size > MAX_ATTACHMENT_BYTES:
            raise forms.ValidationError("说明文件不能超过 8 KiB。")
        if uploaded.content_type != "text/plain":
            raise forms.ValidationError("请选择 UTF-8 纯文本文件。")
        content = uploaded.read(MAX_ATTACHMENT_BYTES + 1)
        if len(content) > MAX_ATTACHMENT_BYTES:
            raise forms.ValidationError("说明文件不能超过 8 KiB。")
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise forms.ValidationError("说明文件须使用 UTF-8 编码。") from exc
        if "\x00" in text:
            raise forms.ValidationError("说明文件不能包含二进制内容。")
        # Return only safe metadata. Never retain a file object/name/content in cleaned data or the session.
        return {"size": len(content), "media_type": "text/plain", "encoding": "UTF-8"}

    def clean(self):
        data = super().clean()
        quantity, price = data.get("quantity"), data.get("unit_price")
        if quantity and data.get("priority") == "urgent" and quantity > 10:
            self.add_error(None, "加急补货每次最多 10 件，请减少数量或选择常规补货。")
        if quantity and price and quantity * price > Decimal("5000.00"):
            self.add_error(None, "本次演练预算不能超过 5000.00 元，请核对数量与单价。")
        if data.get("delivery_date") and data.get("appointment"):
            stamp = data["appointment"]
            local_stamp = timezone.localtime(stamp) if timezone.is_aware(stamp) else stamp
            if local_stamp.date() < data["delivery_date"]:
                self.add_error("appointment", "提货预约不得早于计划到货日期。")
        return data


class ProtectedPreviewForm(forms.Form):
    processed_by = forms.CharField(label="当前经办账号", disabled=True)
    scope = forms.CharField(label="演练范围", initial="仅本账号与当前管理站点的会话预览", disabled=True)


class SubmitActionForm(forms.Form):
    action = forms.ChoiceField(choices=ACTIONS)


def component_demo(request, owner):
    if request.method not in ("GET", "HEAD", "POST"):
        return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
    if not owner.has_view_or_change_permission(request):
        raise PermissionDenied
    site = owner.admin_site
    request.current_app = site.name
    url = reverse(f"{site.name}:catalog_product_components")
    session_key = f"catalog.components.{site.name}.{request.user.pk}"
    tomorrow = timezone.localdate() + timedelta(days=1)
    initial = {"title": "周末门店补货演练", "item": 3, "quantity": 3, "unit_price": Decimal("12.50"),
               "notes": "请核对到货安排。", "priority": "normal", "notify": True,
               "delivery_date": tomorrow, "contact_time": time(9, 0), "appointment": datetime.combine(tomorrow, time(9, 30))}
    post = request.POST if request.method == "POST" else None
    form = ReplenishmentPreviewForm(post, request.FILES if post is not None else None, initial=initial)
    protected = ProtectedPreviewForm(post, prefix="protected", initial={"processed_by": request.user.get_username()})
    if post is not None:
        valid, protected_valid = form.is_valid(), protected.is_valid()
        action_form = SubmitActionForm(post)
        if not action_form.is_valid():
            form.add_error(None, "请使用本页提供的提交按钮。")
            valid = False
        if valid and protected_valid:
            data = form.cleaned_data
            appointment = data["appointment"]
            if timezone.is_aware(appointment):
                appointment = timezone.localtime(appointment)
            request.session[session_key] = {
                "title": data["title"], "item": data["item"], "quantity": data["quantity"],
                "unit_price": format(data["unit_price"], ".2f"), "total": format(data["unit_price"] * data["quantity"], ".2f"),
                "notes": data["notes"], "priority": data["priority"], "notify": data["notify"],
                "delivery_date": data["delivery_date"].isoformat(), "contact_time": data["contact_time"].isoformat(timespec="minutes"),
                "appointment": appointment.isoformat(timespec="minutes"), "warehouse": data["warehouse"],
                "intent": data["intent"], "attachment": data["attachment"],
                "processed_by": protected.cleaned_data["processed_by"], "scope": protected.cleaned_data["scope"],
                "action": action_form.cleaned_data["action"], "recorded_at": timezone.now().isoformat(timespec="seconds"),
            }
            return HttpResponseRedirect(url + "?receipt=1")
    receipt = request.session.get(session_key) if request.GET.get("receipt") == "1" and post is None else None
    details = []
    if receipt:
        details = [
            {"label": "提交动作", "value": dict(ACTIONS)[receipt["action"]]},
            {"label": "实际 name / value", "value": f"action / {receipt['action']}"},
            {"label": "申请名称", "value": receipt["title"]},
            {"label": "补货样品", "value": dict(ITEMS)[receipt["item"]]},
            {"label": "申请数量", "value": receipt["quantity"]},
            {"label": "预算单价 / 合计", "value": f"¥{receipt['unit_price']} / ¥{receipt['total']}"},
            {"label": "优先级", "value": dict(PRIORITIES)[receipt["priority"]]},
            {"label": "演练通知", "value": "已选择" if receipt["notify"] else "未选择"},
            {"label": "计划到货日期", "value": receipt["delivery_date"]},
            {"label": "联系时间 / 提货预约", "value": f"{receipt['contact_time']} / {receipt['appointment']}"},
            {"label": "固定仓库", "value": receipt["warehouse"]},
            {"label": "经办账号 / 范围", "value": f"{receipt['processed_by']} / {receipt['scope']}"},
            {"label": "补货说明", "value": receipt["notes"] or "未填写"},
            {"label": "上传元数据", "value": (f"{receipt['attachment']['size']} 字节 · text/plain · UTF-8"
                                                  if receipt["attachment"] else "未选择文件")},
        ]
    return TemplateResponse(request, "admin/catalog/product/components.html", {
        **site.each_context(request), "title": "基础控件", "workspace_eyebrow": "Nova 组件 · 补货申请演练",
        "workspace_description": "使用真实表单校验数量、预算和到货安排。生成的回执仅保存在当前账号、当前管理站点的会话中。",
        "workspace_has_actions": True, "component_url": url,
        "product_list_url": reverse(f"{site.name}:catalog_product_changelist"),
        "form": form, "protected_form": protected, "receipt": receipt, "receipt_details": details,
    })
