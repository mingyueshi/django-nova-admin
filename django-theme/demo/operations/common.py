from functools import wraps
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db.models import F
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from catalog.models import Product
from catalog.navigation import visible_products

# key, navigation label, required read permission, purpose on the directory page
SECTIONS = (
    ("prices", "多来源比价", "operations.view_feed", "核对报价、采样时间与批次"),
    ("settings", "分组配置", "operations.view_demosite", "调整换算规则并测算生效价格"),
    ("cases", "异常订单", "operations.view_ordercase", "对照付款、库存与处理时间线"),
    ("plans", "采集计划", "operations.view_feed", "试运行、暂停、恢复与查看回执"),
    ("apps", "接入控制台", "operations.view_application", "管理样例凭据并测试连接"),
    ("sites", "站点预览", "operations.view_demosite", "对照桌面和手机店铺外观"),
    ("reviews", "人工审核", "operations.view_review", "核对未结事项并记录审核意见"),
    ("catalogue", "分类选品", "catalog.view_product", "按分类及下级筛选商品"),
)
PERMISSIONS = {name: perm for name, _, perm, _ in SECTIONS}


class StaleEdit(Exception):
    pass


def permitted(user, permission):
    return user.has_perm(permission) or user.has_perm(permission.replace(".view_", ".change_"))


def can_open(user, section):
    if section == "prices" and not permitted(user, "catalog.view_product"):
        return False
    return permitted(user, PERMISSIONS[section])


def admin_page(section=None, *, write=False):
    def decorate(view):
        @wraps(view)
        def checked(request, *args, **kwargs):
            request.current_app = admin.site.name
            if section and not can_open(request.user, section):
                raise PermissionDenied
            if request.method == "POST" and not request.user.has_perm(PERMISSIONS[section].replace(".view_", ".change_")):
                raise PermissionDenied
            try:
                return view(request, *args, **kwargs)
            except StaleEdit:
                return page(request, "conflict", "记录已更新", section, http_status=409)
        return admin.site.admin_view(require_http_methods(["GET", "HEAD", "POST"] if write else ["GET", "HEAD"])(checked))
    return decorate


def save_revision(request, record, **changes):
    if request.POST.get("revision") != str(record.revision):
        raise StaleEdit
    if not type(record).objects.filter(pk=record.pk, revision=record.revision).update(revision=F("revision") + 1, **changes):
        raise StaleEdit


def page(request, template, title, section=None, *, http_status=200, **context):
    sections = [
        {"label": label, "url": reverse("operations:" + name), "current": section == name, "purpose": purpose}
        for name, label, _, purpose in SECTIONS if can_open(request.user, name)
    ]
    if not sections:
        raise PermissionDenied
    return TemplateResponse(request, "operations/" + template + ".html", {
        **admin.site.each_context(request), "title": title, "sections": sections, "section": section,
        "can_edit": bool(section and request.user.has_perm(PERMISSIONS[section].replace(".view_", ".change_"))),
        **context,
    }, status=http_status)


def catalog_products(request):
    owner = admin.site.get_model_admin(Product)
    return visible_products(request, owner, owner.get_queryset(request))


def saved(request, view, text, *args):
    messages.success(request, text)
    return redirect("operations:" + view, *args)
