from hashlib import sha256
import secrets

from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404

from .common import admin_page, page, save_revision, saved
from .models import Application, ApplicationEvent


@admin_page("apps", write=True)
def applications(request, pk=None):
    apps = Application.objects.order_by("pk")
    app = get_object_or_404(apps, pk=pk) if pk else apps.first()
    if request.method == "POST":
        action = request.POST.get("action")
        if not pk or action not in ("issue", "rotate", "revoke", "check"):
            return HttpResponseBadRequest("请选择应用和操作。")
        token = None
        changes = {}
        if (action == "issue" and not app.key_prefix) or (action == "rotate" and app.key_prefix):
            token = "demo_" + secrets.token_urlsafe(24)
            changes = {"key_prefix": token[:14], "key_digest": sha256(token.encode()).hexdigest()}
            result = "签发样例凭据" if action == "issue" else "轮换样例凭据"
        elif action == "revoke" and app.key_prefix:
            changes = {"key_prefix": "", "key_digest": ""}
            result = "已停用凭据"
        elif action == "check":
            candidate = request.POST.get("candidate", "")
            accepted = bool(candidate and app.key_digest and secrets.compare_digest(
                sha256(candidate.encode()).hexdigest(), app.key_digest))
            result = "凭据校验 · 200，凭据有效" if accepted else "凭据校验 · 401，凭据无效"
        else:
            return HttpResponseBadRequest("凭据状态已改变，请刷新页面。")
        with transaction.atomic():
            save_revision(request, app, **changes)
            ApplicationEvent.objects.create(application=app, operator=request.user.get_username(), result=result)
        if token:
            return page(request, "issued", "保存样例凭据", "apps", app=app, token=token)
        return saved(request, "app", result, app.pk)
    return page(request, "apps", "第三方接入控制台", "apps", apps=apps, app=app)
