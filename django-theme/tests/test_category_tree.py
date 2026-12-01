from unittest.mock import patch

from bs4 import BeautifulSoup
from django.contrib import admin
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from catalog.models import Category, CategoryTreeState, Product


class CategoryTreeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.editor = get_user_model().objects.create_user("category-editor", is_staff=True)
        cls.editor.user_permissions.add(Permission.objects.get(codename="change_category"))
        cls.reader = get_user_model().objects.create_user("category-reader", is_staff=True)
        cls.reader.user_permissions.add(Permission.objects.get(codename="view_category"))
        cls.root = Category.objects.create(name="家具", slug="furniture")
        cls.other = Category.objects.create(name="家电", slug="appliances")
        cls.first = Category.objects.create(name="桌子 <A>", slug="desks", parent=cls.root)
        cls.middle = Category.objects.create(name="椅子", slug="chairs", parent=cls.root)
        cls.last = Category.objects.create(name="柜子", slug="cabinets", parent=cls.root)
        cls.leaf = Category.objects.create(name="书桌", slug="study-desks", parent=cls.first)
        cls.product = Product.objects.create(name="样品", sku="TREE-01", price=10, category=cls.first)

    def setUp(self):
        self.client.force_login(self.editor)
        self.tree = reverse("admin:catalog_category_tree")
        self.owner = admin.site.get_model_admin(Category)

    def edit(self, node):
        return reverse("admin:catalog_category_tree_edit", args=[node.pk])

    def token(self, node):
        response = self.client.get(self.edit(node))
        self.assertEqual(response.status_code, 200)
        return str(response.context["version"])

    def move(self, node, *, version=None, **data):
        return self.client.post(self.edit(node), {"version": version or self.token(node), **data})

    def inline(self, node, **data):
        return self.client.post(reverse("admin:catalog_category_tree_update", args=[node.pk]), data)

    def markup(self):
        page = self.client.get(self.tree)
        self.assertEqual(page.status_code, 200)
        return BeautifulSoup(page.content, "html.parser").select_one("ul.category-tree")

    def child_ids(self, node=None):
        tree = self.markup()
        group = tree.select_one(f"#category-{node.pk} > details > ul") if node else tree
        return [item["id"] for item in group.find_all("li", recursive=False)]

    def test_readonly_can_expand_real_tree_without_edit_controls(self):
        self.client.force_login(self.reader)
        listing = reverse("admin:catalog_category_changelist")
        self.assertRedirects(self.client.get(listing), self.tree)
        tree_page = self.client.get(self.tree)
        self.assertContains(tree_page, f'href="{listing}?view=list"')
        self.assertNotContains(tree_page, "新增分类")
        flat = self.client.get(listing, {"view": "list", "q": "furniture"})
        self.assertContains(flat, f'href="{self.tree}"')
        self.assertEqual(list(flat.context["cl"].result_list), [self.root])
        self.assertNotContains(self.client.get(listing, {"_popup": "1"}), self.tree)
        tree = self.markup()
        self.assertEqual([s.text for s in tree.select("summary")], [self.root.name, self.first.name])
        self.assertIsNotNone(tree.select_one(f"#category-{self.first.pk} #category-{self.leaf.pk}"))
        self.assertIsNone(tree.select_one("a,form,button"))
        self.assertEqual(self.client.get(self.edit(self.root)).status_code, 403)
        self.assertEqual(self.client.post(self.edit(self.root), {"action": "parent", "parent": ""}).status_code, 403)
        self.reader.user_permissions.clear()
        self.assertEqual(self.client.get(self.tree).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.tree).status_code, 302)

    def test_tree_toolbar_is_rendered_once_and_respects_add_permission(self):
        listing = reverse("admin:catalog_category_changelist") + "?view=list"
        add = reverse("admin:catalog_category_add")
        for can_add in (False, True):
            with self.subTest(can_add=can_add):
                if can_add:
                    self.editor.user_permissions.add(Permission.objects.get(codename="add_category"))
                result = self.client.get(self.tree)
                soup = BeautifulSoup(result.content, "html.parser")
                toolbar = soup.select("#content .object-tools")
                self.assertEqual(len(toolbar), 1)
                self.assertEqual(len(toolbar[0].select(f'a[href="{listing}"]')), 1)
                self.assertEqual(len(toolbar[0].select(f'a[href="{add}"]')), int(can_add))

    def test_native_and_nova_modes_load_only_their_own_tree_styles(self):
        nova = "nova_admin/tree-workspace.css"
        fallback = "catalog/category-tree.css"
        themed = self.client.get(self.tree)
        self.assertContains(themed, nova)
        self.assertNotContains(themed, fallback)
        with override_settings(NOVA_ADMIN_ENABLED=False):
            native = self.client.get(self.tree)
        self.assertContains(native, fallback)
        self.assertNotContains(native, nova)

    def test_collapsed_branch_keeps_edit_link_separate_from_disclosure(self):
        branch = self.markup().select_one(f"#category-{self.first.pk}")
        details = branch.find("details", recursive=False)
        self.assertFalse(details.has_attr("open"))
        self.assertEqual(details.find("summary").get_text(strip=True), self.first.name)
        self.assertIsNone(details.find("summary").find("a"))
        edit_link = branch.find("a", recursive=False)
        self.assertEqual(edit_link.get_text(), "编辑")
        self.assertEqual(edit_link["href"], reverse("admin:catalog_category_change", args=[self.first.pk]))
        self.assertEqual(edit_link["aria-label"], f"编辑「{self.first.name}」")

    def test_hidden_parent_shows_visible_children_without_leaking_parent(self):
        with patch.object(self.owner, "get_queryset", return_value=Category.objects.exclude(pk=self.root.pk)), patch.object(
            self.owner, "has_view_or_change_permission", side_effect=lambda request, obj=None: obj != self.middle
        ):
            tree = self.markup()
            self.assertNotIn(self.root.name, tree.get_text())
            self.assertNotIn(self.middle.name, tree.get_text())
            self.assertIsNone(tree.select_one(f"#category-{self.root.pk}"))
            visible_child = tree.select_one(f"#category-{self.first.pk}")
            self.assertEqual(visible_child.parent, tree)
            self.assertIsNotNone(tree.select_one(f"#category-{self.first.pk} #category-{self.leaf.pk}"))
            change = reverse("admin:catalog_category_change", args=[self.first.pk])
            self.assertEqual(visible_child.find("a", recursive=False)["href"], change)
            self.assertNotIn("data-tree-sortable", visible_child.attrs)
            self.assertNotContains(self.client.get(change), f'href="{self.edit(self.first)}"')
            self.assertEqual(self.client.get(self.edit(self.first)).status_code, 403)
            choices = self.client.get(self.edit(self.other))
            self.assertNotContains(choices, self.root.name)
            self.assertNotContains(choices, self.middle.name)

    def test_empty_and_fully_hidden_share_empty_state(self):
        with patch.object(self.owner, "get_queryset", return_value=Category.objects.none()):
            self.assertEqual(self.markup().get_text(strip=True), "暂无可查看的分类。")
        with patch.object(self.owner, "has_view_or_change_permission", side_effect=lambda req, obj=None: obj is None):
            self.assertEqual(self.markup().get_text(strip=True), "暂无可查看的分类。")

    def test_reparent_subtree_and_promote_to_root_preserves_product_links(self):
        response = self.move(self.first, action="parent", parent=self.other.pk)
        self.assertRedirects(response, self.tree + f"#category-{self.first.pk}", fetch_redirect_response=False)
        tree = self.markup()
        self.assertIsNotNone(tree.select_one(f"#category-{self.other.pk} #category-{self.first.pk} #category-{self.leaf.pk}"))
        self.assertEqual(self.move(self.first, action="parent", parent="").status_code, 302)
        self.first.refresh_from_db()
        self.leaf.refresh_from_db()
        self.product.refresh_from_db()
        self.assertIsNone(self.first.parent_id)
        self.assertEqual((self.leaf.parent_id, self.product.category_id), (self.first.pk, self.first.pk))
        self.assertEqual(LogEntry.objects.filter(user=self.editor, object_id=str(self.first.pk), action_flag=CHANGE).count(), 2)

    def test_move_up_and_down_within_branch_or_root(self):
        response = self.move(self.middle, action="up", neighbor=self.first.pk)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.child_ids(self.root), [f"category-{n.pk}" for n in (self.middle, self.first, self.last)])
        self.assertEqual(self.move(self.middle, action="down", neighbor=self.first.pk).status_code, 302)
        self.assertEqual(self.child_ids(self.root), [f"category-{n.pk}" for n in (self.first, self.middle, self.last)])
        self.assertEqual(self.move(self.other, action="up", neighbor=self.root.pk).status_code, 302)
        self.assertEqual(self.child_ids(), [f"category-{self.other.pk}", f"category-{self.root.pk}"])
        before = list(Category.objects.values_list("pk", "parent_id", "position"))
        for peer in (self.last, self.other, self.leaf, self.first):
            self.assertEqual(self.move(self.first, action="up", neighbor=peer.pk).status_code, 409)
        self.assertEqual(before, list(Category.objects.values_list("pk", "parent_id", "position")))

    def test_invisible_sibling_slot_is_preserved_and_cannot_be_targeted(self):
        with patch.object(self.owner, "get_queryset", return_value=Category.objects.exclude(pk=self.middle.pk)):
            self.assertEqual(self.move(self.first, action="down", neighbor=self.middle.pk).status_code, 409)
            self.assertEqual(self.move(self.first, action="down", neighbor=self.last.pk).status_code, 302)
        self.middle.refresh_from_db()
        self.assertIsNone(self.middle.position)
        self.assertEqual(self.child_ids(self.root), [f"category-{n.pk}" for n in (self.last, self.middle, self.first)])
        self.assertFalse(LogEntry.objects.filter(object_id=str(self.middle.pk)).exists())

    def test_cycle_checks_include_hidden_intermediate_and_leave_tree_unchanged(self):
        with patch.object(self.owner, "get_queryset", return_value=Category.objects.exclude(pk=self.first.pk)):
            edit = BeautifulSoup(self.client.get(self.edit(self.root)).content, "html.parser")
            targets = [o["value"] for o in edit.select('select[name="parent"] option')]
            self.assertNotIn(str(self.leaf.pk), targets)
            self.assertNotIn(str(self.root.pk), targets)
            version = self.token(self.root)
            for parent in (self.root, self.leaf):
                response = self.move(self.root, action="parent", parent=parent.pk, version=version)
                self.assertContains(response, "分类不能位于自身或其下级分类之下", status_code=400)
        self.root.refresh_from_db()
        self.assertIsNone(self.root.parent_id)
        self.assertFalse(LogEntry.objects.exists())

    def test_model_validates_cycles_and_protects_parents(self):
        self.root.parent = self.leaf
        for operation in (self.root.full_clean, self.root.save):
            with self.assertRaises(ValidationError):
                operation()
        self.root.refresh_from_db()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Category.objects.filter(pk=self.root.pk).update(parent_id=self.root.pk)
        with self.assertRaises(ProtectedError):
            self.root.delete()

    def test_permissions_rechecked_for_source_destination_and_neighbor(self):
        version = self.token(self.first)
        with patch.object(self.owner, "has_change_permission", side_effect=lambda req, obj=None: obj != self.first):
            response = self.move(self.first, action="parent", parent="", version=version)
            self.assertEqual(response.status_code, 403)
        with patch.object(self.owner, "has_change_permission", side_effect=lambda req, obj=None: obj != self.other):
            self.assertEqual(self.move(self.first, action="parent", parent=self.other.pk).status_code, 403)
        with patch.object(self.owner, "get_queryset", return_value=Category.objects.exclude(pk=self.other.pk)):
            self.assertEqual(self.move(self.first, action="parent", parent=self.other.pk).status_code, 404)
            self.assertEqual(self.client.post(self.edit(self.other), {"version": version, "action": "parent", "parent": ""}).status_code, 404)
        with patch.object(self.owner, "has_change_permission", side_effect=lambda req, obj=None: obj != self.middle):
            self.assertEqual(self.move(self.first, action="down", neighbor=self.middle.pk).status_code, 409)
        self.editor.user_permissions.clear()
        self.assertEqual(self.move(self.first, action="parent", parent="", version=version).status_code, 403)
        self.first.refresh_from_db()
        self.assertEqual(self.first.parent_id, self.root.pk)
        self.assertFalse(LogEntry.objects.exists())

    def test_saving_current_parent_preserves_other_edit_forms(self):
        version = self.token(self.first)
        self.assertEqual(self.move(self.first, version=version, action="parent", parent=self.root.pk).status_code, 302)
        self.assertEqual(str(CategoryTreeState.objects.get(pk=1).version), version)
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.move(self.other, version=version, action="up", neighbor=self.root.pk).status_code, 302)

    def test_stale_or_repeated_move_cannot_apply_to_new_tree(self):
        old = self.token(self.first)
        self.assertEqual(self.move(self.first, version=old, action="down", neighbor=self.middle.pk).status_code, 302)
        response = self.move(self.first, version=old, action="parent", parent=self.other.pk)
        self.assertContains(response, "分类树已变化", status_code=409)
        self.assertNotEqual(str(response.context["version"]), old)
        self.first.refresh_from_db()
        self.assertEqual(self.first.parent_id, self.root.pk)
        self.assertEqual(LogEntry.objects.count(), 2)

    def test_rollback_on_log_failure_and_no_mutations_on_invalid_requests(self):
        before = self.token(self.first)
        with patch.object(self.owner, "log_change", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                self.move(self.first, version=before, action="down", neighbor=self.middle.pk)
        self.assertEqual(str(CategoryTreeState.objects.get(pk=1).version), before)
        self.assertEqual(self.client.post(self.tree).status_code, 405)
        self.assertEqual(self.client.put(self.edit(self.first)).status_code, 405)
        for fields in ({"action": "parent"}, {"action": "parent", "parent": "bad"}, {"action": "invalid"}):
            self.assertEqual(self.move(self.first, version=before, **fields).status_code, 400)
        self.assertEqual(self.client.get(self.edit(self.first), {"action": "parent", "parent": ""}).status_code, 200)
        self.first.refresh_from_db()
        self.assertEqual((self.first.parent_id, self.first.position), (self.root.pk, None))
        self.assertFalse(LogEntry.objects.exists())

    def test_full_category_form_updates_details_and_cannot_forge_tree_fields(self):
        self.client.force_login(self.editor)
        url = reverse("admin:catalog_category_change", args=[self.first.pk])
        response = self.client.get(url)
        self.assertContains(response, f'href="{self.tree}#category-{self.first.pk}"')
        self.assertContains(response, f'href="{self.edit(self.first)}"')
        page = BeautifulSoup(response.content, "html.parser")
        self.assertIsNotNone(page.select_one('input[name="slug"]'))
        self.assertIsNone(page.select_one('[name="parent"],[name="position"]'))
        self.assertEqual(self.move(self.first, action="parent", parent=self.other.pk).status_code, 302)
        self.assertEqual(self.client.post(url, {"name": "新名称", "slug": "new-category-slug", "_save": "保存",
                                               "parent": self.leaf.pk, "position": 12}).status_code, 302)
        self.first.refresh_from_db()
        self.assertEqual((self.first.name, self.first.slug, self.first.parent_id, self.first.position),
                         ("新名称", "new-category-slug", self.other.pk, None))
        self.product.refresh_from_db()
        self.assertEqual(self.product.category_id, self.first.pk)

    def test_inline_rename_validates_and_preserves_category_identity(self):
        original = self.first.name
        version = self.token(self.first)
        for name in ("  ", "名" * 81):
            self.assertEqual(self.inline(self.first, action="rename", previous_name=original, name=name).status_code, 400)
        name = self.inline(self.first, action="rename", previous_name=original, name="  书房桌椅  ")
        self.assertEqual(name.json(), {"name": "书房桌椅"})
        self.assertEqual(self.inline(self.first, action="rename", previous_name=original, name="旧表单").status_code, 409)
        self.first.refresh_from_db()
        self.assertEqual((self.first.name, self.first.slug, self.first.parent_id, self.first.position),
                         ("书房桌椅", "desks", self.root.pk, None))
        self.assertEqual(str(CategoryTreeState.objects.get(pk=1).version), version)
        self.assertEqual(LogEntry.objects.filter(object_id=str(self.first.pk), action_flag=CHANGE).count(), 1)
        self.client.force_login(self.reader)
        self.assertEqual(self.inline(self.first, action="rename", previous_name=self.first.name, name="改名").status_code, 403)

    def test_inline_reorder_checks_version_and_writable_sibling_range(self):
        old = self.token(self.last)
        with patch.object(self.owner, "has_change_permission", side_effect=lambda request, obj=None: obj != self.middle):
            self.assertEqual(self.inline(self.last, version=old, action="before", target=self.first.pk).status_code, 403)
        order = self.inline(self.last, version=old, action="before", target=self.first.pk)
        self.assertEqual(order.status_code, 200)
        self.assertTrue(order.json()["changed"])
        self.assertEqual(self.child_ids(self.root), [f"category-{node.pk}" for node in (self.last, self.first, self.middle)])
        self.assertEqual(self.inline(self.last, version=old, action="after", target=self.middle.pk).status_code, 409)
        current = order.json()["version"]
        self.assertEqual(self.inline(self.last, version=current, action="before", target=self.first.pk).json(),
                         {"version": current, "changed": False})
        self.assertEqual(LogEntry.objects.filter(action_flag=CHANGE).count(), 3)

    def test_inline_edges_place_a_subtree_at_the_targets_level(self):
        version = self.token(self.first)
        promoted = self.inline(self.first, version=version, action="before", target=self.root.pk)
        self.assertEqual(promoted.status_code, 200)
        self.assertEqual(self.child_ids(), [f"category-{node.pk}" for node in (self.first, self.root, self.other)])
        self.assertEqual(self.child_ids(self.first), [f"category-{self.leaf.pk}"])
        version = promoted.json()["version"]
        self.assertEqual(self.inline(self.first, version=version, action="after", target=self.leaf.pk).status_code, 400)
        with patch.object(self.owner, "has_change_permission", side_effect=lambda request, obj=None: obj != self.root):
            self.assertEqual(self.inline(self.first, version=version, action="after", target=self.middle.pk).status_code, 403)
        nested = self.inline(self.first, version=version, action="after", target=self.middle.pk)
        self.assertEqual(nested.status_code, 200)
        self.assertEqual(self.child_ids(self.root), [f"category-{node.pk}" for node in (self.middle, self.first, self.last)])
        self.assertEqual(self.child_ids(self.first), [f"category-{self.leaf.pk}"])

    def test_inline_undo_restores_parent_and_all_position_slots(self):
        def positions():
            return list(Category.objects.order_by("pk").values_list("pk", "parent_id", "position"))

        for node, action, target, parent, following in (
            (self.last, "before", self.first, self.root, None),
            (self.first, "before", self.root, self.root, self.middle),
            (self.leaf, "inside", self.other, self.first, None),
            (self.other, "inside", self.first, None, None),
        ):
            with self.subTest(node=node, action=action):
                original = positions()
                move = self.inline(node, version=self.token(node), action=action, target=target.pk)
                self.assertEqual(move.status_code, 200)
                self.assertNotEqual(positions(), original)
                restore = self.inline(node, action="undo", token=move.json()["undo_token"])
                self.assertEqual(restore.status_code, 200)
                self.assertEqual(restore.json()["parent"], str(parent.pk) if parent else None)
                self.assertEqual(restore.json()["next_sibling"], str(following.pk) if following else None)
                self.assertEqual(positions(), original)

    def test_inline_undo_rechecks_scope_and_cannot_replay(self):
        move = self.inline(self.last, version=self.token(self.last), action="before", target=self.first.pk)
        token = move.json()["undo_token"]
        self.assertEqual(self.inline(self.first, action="undo", token=token).status_code, 400)
        self.assertEqual(self.inline(self.last, action="undo", token=token + "x").status_code, 400)
        with patch.object(self.owner, "has_change_permission", side_effect=lambda request, obj=None: obj != self.middle):
            self.assertEqual(self.inline(self.last, action="undo", token=token).status_code, 403)
        self.assertEqual(self.inline(self.last, action="undo", token=token).status_code, 200)
        self.assertEqual(self.inline(self.last, action="undo", token=token).status_code, 409)

    def test_inline_undo_restores_order_with_visible_children_of_a_hidden_parent(self):
        last_root = Category.objects.create(name="灯具", slug="lighting")
        queryset = Category.objects.exclude(pk=self.root.pk)
        with patch.object(self.owner, "get_queryset", return_value=queryset):
            original = self.child_ids()
            move = self.inline(self.other, version=self.token(self.other), action="after", target=last_root.pk)
            self.assertEqual(move.status_code, 200)
            restore = self.inline(self.other, action="undo", token=move.json()["undo_token"])
            self.assertEqual(restore.status_code, 200)
            self.assertEqual(restore.json()["next_sibling"], str(self.first.pk))
            self.assertEqual(self.child_ids(), original)

    def test_inline_undo_does_not_overwrite_a_newer_move(self):
        first = self.inline(self.first, version=self.token(self.first), action="inside", target=self.other.pk)
        second = self.inline(self.first, version=first.json()["version"], action="before", target=self.root.pk)
        self.assertTrue(second.json()["changed"])
        self.assertEqual(self.inline(self.first, action="undo", token=first.json()["undo_token"]).status_code, 409)
        self.first.refresh_from_db()
        self.assertIsNone(self.first.parent_id)
        self.assertEqual(str(CategoryTreeState.objects.get(pk=1).version), second.json()["version"])

    def test_inline_move_preserves_subtree_and_rechecks_permissions_and_cycles(self):
        existing = Category.objects.create(name="小家电", slug="small-appliances", parent=self.other, position=100)
        hidden = Category.objects.create(name="隐藏分类", slug="hidden-appliances", parent=self.other, position=99)
        version = self.token(self.first)
        with patch.object(self.owner, "has_change_permission", side_effect=lambda request, obj=None: obj != self.other):
            self.assertEqual(self.inline(self.first, version=version, action="inside", target=self.other.pk).status_code, 403)
        with patch.object(self.owner, "get_queryset", return_value=Category.objects.exclude(pk=hidden.pk)):
            moved = self.inline(self.first, version=version, action="inside", target=self.other.pk)
        self.assertEqual(moved.status_code, 200)
        self.assertTrue(moved.json()["changed"])
        self.assertEqual(moved.json()["next_sibling"], str(existing.pk))
        self.first.refresh_from_db()
        self.leaf.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual((self.first.parent_id, self.first.position), (self.other.pk, None))
        self.assertEqual((self.leaf.parent_id, self.product.category_id), (self.first.pk, self.first.pk))
        self.assertEqual(self.child_ids(self.other), [f"category-{node.pk}" for node in (self.first, hidden, existing)])
        self.assertEqual(self.inline(self.first, version=version, action="inside", target=self.root.pk).status_code, 409)
        current = moved.json()["version"]
        for target in (self.first, self.leaf):
            self.assertEqual(self.inline(self.first, version=current, action="inside", target=target.pk).status_code, 400)
        self.assertEqual(self.inline(self.first, version=current, action="inside", target=self.other.pk).json(),
                         {"version": current, "changed": False})
        self.assertEqual(LogEntry.objects.filter(action_flag=CHANGE).count(), 1)

    def test_forms_are_csrf_protected(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.editor)
        url = self.edit(self.first)
        form = BeautifulSoup(client.get(url).content, "html.parser").find("select", attrs={"name": "parent"}).find_parent("form")
        data = {"action": "parent", "parent": "", "version": form.find("input", attrs={"name": "version"})["value"]}
        self.assertEqual(client.post(url, data).status_code, 403)
        quick = reverse("admin:catalog_category_tree_update", args=[self.first.pk])
        self.assertEqual(client.post(quick, {"action": "rename", "name": "改名"}).status_code, 403)
        data["csrfmiddlewaretoken"] = form.find("input", attrs={"name": "csrfmiddlewaretoken"})["value"]
        self.assertEqual(client.post(url, data).status_code, 302)

    @override_settings(ROOT_URLCONF="tests.multisite_urls")
    def test_current_site_owns_links_permissions_and_scope(self):
        from tests.multisite_urls import warehouse_site

        self.tree = reverse("warehouse:catalog_category_tree")
        edit = reverse("warehouse:catalog_category_tree_edit", args=[self.first.pk])
        change = reverse("warehouse:catalog_category_change", args=[self.first.pk])
        owner = warehouse_site.get_model_admin(Category)
        listing = reverse("warehouse:catalog_category_changelist")
        self.assertRedirects(self.client.get(listing), self.tree)
        self.assertContains(self.client.get(listing, {"view": "list"}), f'href="{self.tree}"')
        self.assertContains(self.client.get(self.tree), f'href="{change}"')
        self.assertContains(self.client.get(change), f'href="{edit}"')
        version = self.client.get(edit).context["version"]
        data = {"version": version, "action": "parent", "parent": ""}
        with patch.object(owner, "get_queryset", return_value=Category.objects.exclude(pk=self.first.pk)):
            self.assertEqual(self.client.post(edit, data).status_code, 404)
        self.assertEqual(self.client.get(reverse("review:catalog_category_tree")).status_code, 302)
        self.assertRedirects(self.client.post(edit, data), self.tree + f"#category-{self.first.pk}", fetch_redirect_response=False)
