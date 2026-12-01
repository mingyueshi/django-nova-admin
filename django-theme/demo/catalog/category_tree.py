"""Demo category hierarchy, scoped to the current CategoryAdmin registration."""
from collections import defaultdict
from uuid import uuid4

from django import VERSION as DJANGO_VERSION, forms
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404, HttpResponseNotAllowed, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import reverse

from .models import Category, CategoryTreeState


def can_view_tree(request, owner):
    return (owner.has_module_permission(request) and owner.has_view_or_change_permission(request)
            and "name" in owner.get_list_display(request))


def visible_categories(request, owner, queryset):
    return (obj for obj in queryset.distinct() if owner.has_view_or_change_permission(request, obj))


class TreeScope:
    def __init__(self, request, owner, queryset):
        visible = list(visible_categories(request, owner, queryset))
        self.nodes = {obj.pk: obj for obj in sorted(visible, key=lambda obj: (obj.tree_position, obj.pk))}
        self.writable = set()
        if owner.has_change_permission(request):
            self.writable = {obj.pk for obj in visible if owner.has_change_permission(request, obj)}

    def can_move(self, obj):
        return obj.pk in self.writable and (obj.parent_id is None or obj.parent_id in self.writable)

    def editable_node(self, pk):
        if pk not in self.nodes:
            raise Http404
        obj = self.nodes[pk]
        if not self.can_move(obj):
            raise PermissionDenied
        return obj

    def displayed_parent(self, node):
        # Keep a visible child available without exposing its invisible parent.
        return node.parent_id if node.parent_id in self.nodes else None

    def rows(self):
        children = defaultdict(list)
        for node in self.nodes.values():
            children[self.displayed_parent(node)].append(node)
        # Emit nested lists iteratively so even deep trees do not recurse in Python or in templates.
        stack = [(root, True) for root in reversed(children[None])]
        while stack:
            node, root = stack.pop()
            if node is None:
                yield None  # close this branch
                continue
            branch = children[node.pk]
            yield {"category": node, "branch": bool(branch), "root": root,
                   "movable": self.can_move(node), "editable": node.pk in self.writable}
            if branch:
                stack.append((None, False))
                stack.extend((child, False) for child in reversed(branch))

    def siblings(self, node):
        return [obj for obj in self.nodes.values() if obj.parent_id == node.parent_id]

    def neighbors(self, node):
        siblings = self.siblings(node)
        index = siblings.index(node)
        neighbors = {}
        for action, offset in (("up", -1), ("down", 1)):
            at = index + offset
            if 0 <= at < len(siblings) and siblings[at].pk in self.writable:
                neighbors[action] = siblings[at]
        return neighbors


def tree_context(request, owner, title):
    request.current_app = owner.admin_site.name
    return {**owner.admin_site.each_context(request), "opts": owner.opts, "title": title}


def category_tree(request, owner):
    if not can_view_tree(request, owner):
        raise PermissionDenied
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD"])
    context = tree_context(request, owner, "商品分类树")
    categories = owner.get_queryset(request)
    if owner.has_change_permission(request):
        db = categories.select_for_update().db
        categories = categories.using(db)
        state, _ = CategoryTreeState.objects.using(db).get_or_create(pk=1)
        context["tree_version"] = state.version
    context["rows"] = TreeScope(request, owner, categories).rows()
    context["can_add_category"] = owner.has_add_permission(request)
    # Django 5.2 and 6.0 render object-tools inside the overridden content block.
    context["category_tools_in_content"] = DJANGO_VERSION < (6, 1)
    return TemplateResponse(request, "admin/catalog/category/tree.html", context)


class MoveForm(forms.Form):
    version = forms.UUIDField()
    action = forms.ChoiceField(choices=[("parent", "调整父分类"), ("up", "上移"), ("down", "下移")])
    parent = forms.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    neighbor = forms.IntegerField(required=False, min_value=1, max_value=2**63 - 1)


class TreeChanged(Exception):
    pass


class InlineNameForm(forms.Form):
    name = Category._meta.get_field("name").formfield()
    previous_name = forms.CharField(max_length=80, required=False, strip=False)


class InlineOrderForm(forms.Form):
    version = forms.UUIDField()
    action = forms.ChoiceField(choices=[("before", "之前"), ("after", "之后"), ("inside", "移入")])
    target = forms.IntegerField(min_value=1, max_value=2**63 - 1)


class UndoMoveForm(forms.Form):
    token = forms.CharField(strip=False)


def claim_tree_version(states, version):
    updated = uuid4()
    if not states.filter(pk=1, version=version).update(version=updated):
        raise TreeChanged("分类树已变化，请刷新后重试。")
    return updated


def reorder_siblings(request, owner, categories, scope, node, data):
    target = scope.editable_node(data["target"])
    if node == target:
        return False, []
    moved = move_to_parent(request, owner, scope, node, categories, target.parent_id)
    siblings = scope.siblings(node)
    old_index = siblings.index(node)
    target_index = siblings.index(target)
    new_index = target_index + (data["action"] == "after") - (old_index < target_index)
    if old_index == new_index:
        return moved, []
    first, last = sorted((old_index, new_index))
    affected = siblings[first:last + 1]
    if any(sibling.pk not in scope.writable for sibling in affected):
        raise PermissionDenied
    slots = [sibling.tree_position for sibling in affected]
    siblings.pop(old_index)
    siblings.insert(new_index, node)
    reordered = siblings[first:last + 1]
    previous_positions = []
    for sibling, slot in zip(reordered, slots):
        if sibling.position != slot:
            previous_positions.append((sibling.pk, sibling.position))
        sibling.position = slot
    if sorted(siblings, key=lambda sibling: (sibling.tree_position, sibling.pk)) != siblings:
        raise TreeChanged("当前分类顺序有冲突，请刷新后重试。")
    if categories.bulk_update(reordered, ["position"]) != len(reordered):
        raise TreeChanged("分类树已变化，请刷新后重试。")
    for sibling in reordered:
        owner.log_change(request, sibling, [{"changed": {"fields": ["同级顺序"]}}])
    return True, previous_positions


def move_to_parent(request, owner, scope, node, categories, parent):
    if parent is not None:
        if parent not in scope.nodes:
            raise Http404
        if parent not in scope.writable:
            raise PermissionDenied
    if node.parent_id == parent:
        return False
    node.parent_id = parent
    node.validate_parent(categories.db)
    if not categories.filter(pk=node.pk).update(parent_id=parent):
        raise TreeChanged("分类树已变化，请刷新后重试。")
    owner.log_change(request, node, [{"changed": {"fields": ["父分类"]}}])
    return True


def rename_category(request, owner, categories, pk, data):
    entry = categories.filter(pk=pk)
    node = get_object_or_404(entry.select_for_update())
    if not owner.has_view_or_change_permission(request, node):
        raise Http404
    if not owner.has_change_permission(request, node):
        raise PermissionDenied
    name = data["name"]
    if node.name == name:
        return name
    previous_name = data["previous_name"]
    if node.name != previous_name or not entry.filter(name=previous_name).update(name=name):
        raise TreeChanged("分类名称已被修改，请刷新后重试。")
    node.name = name
    owner.log_change(request, node, [{"changed": {"fields": ["分类名称"]}}])
    return name


def restore_tree_move(request, owner, scope, node, categories, undo):
    siblings = [(scope.editable_node(pk), position) for pk, position in undo["positions"]]
    move_to_parent(request, owner, scope, node, categories, undo["parent"])
    for sibling, position in siblings:
        sibling.position = position
    if siblings:
        restored = [sibling for sibling, _ in siblings]
        if categories.bulk_update(restored, ["position"]) != len(restored):
            raise TreeChanged("分类树已变化，请刷新后重试。")
        for sibling in restored:
            owner.log_change(request, sibling, [{"changed": {"fields": ["同级顺序"]}}])


def tree_placement(scope, node):
    parent = scope.displayed_parent(node)
    siblings = sorted(
        (obj for obj in scope.nodes.values() if scope.displayed_parent(obj) == parent),
        key=lambda obj: (obj.tree_position, obj.pk),
    )
    next_index = siblings.index(node) + 1
    return {
        "parent": str(parent) if parent is not None else None,
        "next_sibling": str(siblings[next_index].pk) if next_index < len(siblings) else None,
    }


def update_category_tree(request, owner, pk):
    if not can_view_tree(request, owner) or not owner.has_change_permission(request):
        raise PermissionDenied
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    action = request.POST.get("action")
    form_type = {"rename": InlineNameForm, "undo": UndoMoveForm}.get(action, InlineOrderForm)
    form = form_type(request.POST)
    if not form.is_valid():
        return JsonResponse({"error": next(iter(form.errors.values()))[0]}, status=400)

    categories = owner.get_queryset(request)
    db = categories.select_for_update().db
    categories = categories.using(db)
    states = CategoryTreeState.objects.using(db)
    data = form.cleaned_data
    undo = None
    salt = f"catalog.category-tree.undo.{owner.admin_site.name}.{db}.{request.user.pk}.{pk}"
    if action == "undo":
        try:
            undo = signing.loads(data["token"], salt=salt)
        except signing.BadSignature:
            return JsonResponse({"error": "撤销记录无效。"}, status=400)

    try:
        with transaction.atomic(using=db):
            if action == "rename":
                return JsonResponse({"name": rename_category(request, owner, categories, pk, data)})
            previous_version = undo["version"] if undo else data["version"]
            version = claim_tree_version(states, previous_version)
            scope = TreeScope(request, owner, categories)
            node = scope.editable_node(pk)
            if undo:
                restore_tree_move(request, owner, scope, node, categories, undo)
                return JsonResponse({"version": version, "changed": True, **tree_placement(scope, node)})
            previous_parent = node.parent_id
            if action == "inside":
                changed = move_to_parent(request, owner, scope, node, categories, data["target"])
                previous_positions = []
            else:
                changed, previous_positions = reorder_siblings(request, owner, categories, scope, node, data)
            if not changed:
                states.filter(pk=1).update(version=previous_version)
                return JsonResponse({"version": previous_version, "changed": False})
            undo_token = signing.dumps(
                {"version": str(version), "parent": previous_parent, "positions": previous_positions},
                salt=salt, compress=True,
            )
            return JsonResponse({
                "version": version, "changed": True, "undo_token": undo_token, **tree_placement(scope, node),
            })
    except TreeChanged as exc:
        message = "分类树已变化，请刷新核对当前位置。" if undo else str(exc)
        return JsonResponse({"error": message}, status=409)
    except ValidationError as exc:
        return JsonResponse({"error": " ".join(exc.messages)}, status=400)


def parent_options(scope, node, db):
    # A descendant can be visible even when an intermediate parent is hidden.
    children = defaultdict(list)
    for pk, parent in Category.objects.using(db).order_by().values_list("pk", "parent_id"):
        children[parent].append(pk)
    excluded = set()
    stack = [node.pk]
    while stack:
        pk = stack.pop()
        if pk not in excluded:
            excluded.add(pk)
            stack.extend(children[pk])
    options = []
    for obj in scope.nodes.values():
        if obj.pk in scope.writable and obj.pk not in excluded:
            path = [obj.name]
            parent = scope.nodes.get(obj.parent_id)
            seen = {obj.pk}
            while parent is not None and parent.pk not in seen:
                seen.add(parent.pk)
                path.append(parent.name)
                parent = scope.nodes.get(parent.parent_id)
            options.append({"pk": obj.pk, "label": " / ".join(reversed(path))})
    return options


def apply_move(request, owner, scope, node, data, categories):
    action = data["action"]
    if action == "parent":
        # An omitted field is a malformed request; the explicit empty choice means root.
        if "parent" not in request.POST:
            raise ValidationError("请选择父分类或顶级分类。")
        return move_to_parent(request, owner, scope, node, categories, data["parent"])
    else:
        peer = scope.neighbors(node).get(action)
        if peer is None or peer.pk != data["neighbor"]:
            raise TreeChanged
        # Exchange exactly two visible, writable siblings' slots; gaps belong to other nodes.
        if not categories.filter(pk=node.pk).update(position=peer.tree_position):
            raise TreeChanged
        if not categories.filter(pk=peer.pk).update(position=node.tree_position):
            raise TreeChanged
        for changed in (node, peer):
            owner.log_change(request, changed, [{"changed": {"fields": ["同级顺序"]}}])
    return True


def edit_category_tree(request, owner, pk):
    if not can_view_tree(request, owner) or not owner.has_change_permission(request):
        raise PermissionDenied
    if request.method not in ("GET", "HEAD", "POST"):
        return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
    # Resolve an explicit admin database or the write router before reading edit state.
    categories = owner.get_queryset(request)
    db = categories.select_for_update().db
    categories = categories.using(db)
    states = CategoryTreeState.objects.using(db)
    error, status = "", 200
    if request.method == "POST":
        form = MoveForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic(using=db):
                    # First statement is a write, including on SQLite. Opposite concurrent
                    # moves cannot both validate against the same old ancestry.
                    claim_tree_version(states, form.cleaned_data["version"])
                    scope = TreeScope(request, owner, categories)
                    node = scope.editable_node(pk)
                    changed = apply_move(request, owner, scope, node, form.cleaned_data, categories)
                    if not changed:
                        states.filter(pk=1).update(version=form.cleaned_data["version"])
            except TreeChanged:
                error, status = "分类树已变化，请核对当前位置后重试。", 409
            except ValidationError as exc:
                error, status = " ".join(exc.messages), 400
            else:
                owner.message_user(request, f"已保存「{node.name}」的分类位置。" if changed else f"「{node.name}」已在该位置。")
                url = reverse("admin:catalog_category_tree", current_app=owner.admin_site.name)
                return HttpResponseRedirect(f"{url}#category-{pk}")
        else:
            error, status = "提交的分类位置无效，请重新选择。", 400

    state, _ = states.get_or_create(pk=1)
    scope = TreeScope(request, owner, categories)
    node = scope.editable_node(pk)
    context = tree_context(request, owner, f"调整分类位置 · {node.name}")
    context.update(node=node, version=state.version, parents=parent_options(scope, node, db),
                   neighbors=scope.neighbors(node), error=error)
    return TemplateResponse(request, "admin/catalog/category/tree_edit.html", context, status=status)
