"""Real native admin variants, including ownership and save-as contracts."""
from datetime import date
from io import StringIO

from django.contrib import admin
from django.contrib.admin.models import ADDITION, LogEntry
from django.contrib.admin.widgets import FilteredSelectMultiple, ForeignKeyRawIdWidget
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.admin import GenericTabularInline
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import CollectionStage, ContentNote, MemberProfile, NewsItem, Product, ProductCollection
from catalog.seed_collections import seed_collections
from nova_admin.preferences import SESSION_KEY


NOTE_PREFIX = "catalog-contentnote-content_type-object_id"


class NativeCollectionAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser(username="collection-admin", password=None)
        cls.staff = get_user_model().objects.create_user(username="collection-viewer", is_staff=True, password=None)
        cls.product = Product.objects.create(name="专题键盘", sku="COLLECTION-KEYBOARD", price="99.00")
        cls.other_product = Product.objects.create(name="专题支架", sku="COLLECTION-STAND", price="49.00")
        cls.owner = MemberProfile.objects.create(name="合成负责人", member_code="COLLECTION-OWNER", joined_at=date(2026, 9, 1))
        cls.collection = ProductCollection.objects.create(title="秋日专题", starts_on=date(2026, 9, 24),
                                                         ends_on=date(2026, 9, 30), featured_product=cls.product)
        cls.collection.products.add(cls.product)
        cls.stage = CollectionStage.objects.create(collection=cls.collection, title="资料复核", position=1,
                                                  owner=cls.owner, due_on=date(2026, 9, 25), instructions="检查商品资料")
        cls.note = ContentNote.objects.create(content_object=cls.collection, title="专题范围", body="原始协作说明")

    def setUp(self):
        self.client.force_login(self.user)
        self.list_url = reverse("admin:catalog_productcollection_changelist")
        self.add_url = reverse("admin:catalog_productcollection_add")
        self.change_url = reverse("admin:catalog_productcollection_change", args=[self.collection.pk])

    def set_mode(self, mode):
        session = self.client.session
        session[SESSION_KEY] = mode
        session.save()

    def data(self, adding=False, **overrides):
        data = {
            "title": "新的专题方案", "starts_on": "2026-09-24", "ends_on": "2026-09-30", "summary": "核对后的计划",
            "featured_product": str(self.product.pk), "products": [str(self.product.pk), str(self.other_product.pk)],
            "stages-TOTAL_FORMS": "1", "stages-INITIAL_FORMS": "0" if adding else "1",
            "stages-MIN_NUM_FORMS": "0", "stages-MAX_NUM_FORMS": "1000",
            "stages-0-title": "资料复核", "stages-0-position": "1", "stages-0-owner": str(self.owner.pk),
            "stages-0-due_on": "2026-09-25", "stages-0-instructions": "检查商品资料",
            f"{NOTE_PREFIX}-TOTAL_FORMS": "1", f"{NOTE_PREFIX}-INITIAL_FORMS": "0" if adding else "1",
            f"{NOTE_PREFIX}-MIN_NUM_FORMS": "0", f"{NOTE_PREFIX}-MAX_NUM_FORMS": "1000",
            f"{NOTE_PREFIX}-0-title": "专题范围", f"{NOTE_PREFIX}-0-body": "原始协作说明", "_save": "Save",
        }
        if not adding:
            data.update({"stages-0-id": str(self.stage.pk), "stages-0-collection": str(self.collection.pk),
                         f"{NOTE_PREFIX}-0-id": str(self.note.pk)})
        data.update(overrides)
        return data

    def test_native_widgets_and_dynamic_inline_templates_in_three_modes(self):
        for mode in ("dark", "light", "native"):
            with self.subTest(mode=mode):
                self.set_mode(mode)
                response = self.client.get(self.change_url)
                self.assertEqual(response.status_code, 200)
                form = response.context["adminform"].form
                widget = form.fields["products"].widget.widget
                self.assertIsInstance(widget, FilteredSelectMultiple)
                self.assertTrue(widget.is_stacked)
                self.assertIsInstance(form.fields["featured_product"].widget, ForeignKeyRawIdWidget)
                stage, note = response.context["inline_admin_formsets"]
                self.assertIsInstance(stage.opts, admin.StackedInline)
                self.assertIsInstance(note.opts, GenericTabularInline)
                self.assertEqual(stage.formset.prefix, "stages")
                self.assertEqual(note.formset.prefix, NOTE_PREFIX)
                self.assertContains(response, 'id="stages-empty"')
                self.assertContains(response, f'id="{NOTE_PREFIX}-empty"')
                self.assertContains(response, 'id="add_id_stages-0-owner"')
                self.assertContains(response, 'id="lookup_id_featured_product"')
                self.assertContains(response, 'name="_saveasnew"')
                self.assertContains(response, "admin/js/inlines.js")
                self.assertContains(response, "admin/js/SelectFilter2.js")
                if mode != "native":
                    self.assertContains(response, 'data-layout="tabs"')

    def test_add_persists_both_inline_types_m2m_and_native_audit(self):
        response = self.client.post(self.add_url, self.data(adding=True))
        self.assertRedirects(response, self.list_url)
        collection = ProductCollection.objects.get(title="新的专题方案")
        self.assertEqual(set(collection.products.all()), {self.product, self.other_product})
        self.assertEqual(collection.stages.get().owner, self.owner)
        self.assertEqual(collection.notes.get().content_object, collection)
        self.assertTrue(LogEntry.objects.filter(content_type=ContentType.objects.get_for_model(ProductCollection),
                                               object_id=str(collection.pk), action_flag=ADDITION).exists())

    def test_save_as_copies_relations_and_preserves_original_in_three_modes(self):
        original = ProductCollection.objects.values().get(pk=self.collection.pk)
        original_stage = CollectionStage.objects.values().get(pk=self.stage.pk)
        original_note = ContentNote.objects.values().get(pk=self.note.pk)
        for mode in ("dark", "light", "native"):
            with self.subTest(mode=mode):
                self.set_mode(mode)
                data = self.data(title=f"复制专题 {mode}", _saveasnew="Save as new")
                data.pop("_save")
                response = self.client.post(self.change_url, data)
                clone = ProductCollection.objects.get(title=f"复制专题 {mode}")
                self.assertRedirects(response, reverse("admin:catalog_productcollection_change", args=[clone.pk]))
                self.assertNotEqual(clone.pk, self.collection.pk)
                self.assertEqual(set(clone.products.all()), {self.product, self.other_product})
                self.assertEqual(clone.featured_product, self.product)
                self.assertEqual(clone.stages.count(), 1)
                self.assertEqual(clone.stages.get().owner, self.owner)
                self.assertNotEqual(clone.stages.get().pk, self.stage.pk)
                self.assertEqual(clone.notes.count(), 1)
                self.assertNotEqual(clone.notes.get().pk, self.note.pk)
                self.assertEqual(clone.notes.get().content_object, clone)
                self.assertEqual(ProductCollection.objects.values().get(pk=self.collection.pk), original)
                self.assertEqual(CollectionStage.objects.values().get(pk=self.stage.pk), original_stage)
                self.assertEqual(ContentNote.objects.values().get(pk=self.note.pk), original_note)
                self.assertEqual(list(self.collection.products.all()), [self.product])

    def test_date_hierarchy_filters_real_records(self):
        october = ProductCollection.objects.create(title="十月专题", starts_on=date(2026, 10, 8), ends_on=date(2026, 10, 15))
        ProductCollection.objects.create(title="去年专题", starts_on=date(2025, 10, 8), ends_on=date(2025, 10, 15))
        response = self.client.get(self.list_url, {"starts_on__year": "2026", "starts_on__month": "10"})
        self.assertEqual(list(response.context["cl"].queryset), [october])
        self.assertContains(response, "starts_on__day=8")
        self.assertContains(response, "starts_on__year=2026")

    def test_invalid_dynamic_stacked_row_keeps_all_records_unchanged(self):
        data = self.data(**{
            "stages-TOTAL_FORMS": "2", "stages-1-title": "新增发布复核", "stages-1-position": "2",
            "stages-1-owner": str(self.owner.pk), "stages-1-due_on": "2026-10-01", "stages-1-instructions": "日期故意超出专题范围",
        })
        response = self.client.post(self.change_url, data)
        self.assertEqual(response.status_code, 200)
        stage = response.context["inline_admin_formsets"][0].formset
        self.assertIn("due_on", stage.forms[1].errors)
        self.assertContains(response, 'id="id_stages-1-due_on_error"')
        self.assertContains(response, "日期故意超出专题范围")
        self.collection.refresh_from_db()
        self.assertEqual(self.collection.title, "秋日专题")
        self.assertEqual(self.collection.stages.count(), 1)
        self.assertEqual(list(self.collection.products.all()), [self.product])

    def test_invalid_dynamic_generic_row_preserves_parent(self):
        data = self.data(**{f"{NOTE_PREFIX}-TOTAL_FORMS": "2", f"{NOTE_PREFIX}-1-title": "待补说明",
                            f"{NOTE_PREFIX}-1-body": ""})
        response = self.client.post(self.change_url, data)
        self.assertEqual(response.status_code, 200)
        note = response.context["inline_admin_formsets"][1].formset
        self.assertIn("body", note.forms[1].errors)
        self.assertEqual(self.collection.notes.count(), 1)
        self.collection.refresh_from_db()
        self.assertEqual(self.collection.title, "秋日专题")

    def test_delete_and_replace_dynamic_rows_in_both_inlines(self):
        data = self.data(**{
            "stages-TOTAL_FORMS": "2", "stages-0-DELETE": "on",
            "stages-1-title": "新的阶段", "stages-1-position": "2", "stages-1-owner": str(self.owner.pk),
            "stages-1-due_on": "2026-09-28", "stages-1-instructions": "替换已删除阶段",
            f"{NOTE_PREFIX}-TOTAL_FORMS": "2", f"{NOTE_PREFIX}-0-DELETE": "on",
            f"{NOTE_PREFIX}-1-title": "新协作说明", f"{NOTE_PREFIX}-1-body": "保留新的说明",
        })
        self.assertRedirects(self.client.post(self.change_url, data), self.list_url)
        self.assertFalse(CollectionStage.objects.filter(pk=self.stage.pk).exists())
        self.assertFalse(ContentNote.objects.filter(pk=self.note.pk).exists())
        self.assertEqual(self.collection.stages.get().title, "新的阶段")
        self.assertEqual(self.collection.notes.get().title, "新协作说明")

    def foreign_notes(self):
        # Same numeric PK in a different parent type must not collide.
        news = NewsItem.objects.create(pk=self.collection.pk, title="新闻父记录")
        other = ProductCollection.objects.create(title="其他专题", starts_on=date(2026, 10, 1), ends_on=date(2026, 10, 8))
        return [ContentNote.objects.create(content_object=parent, title=f"隔离备注 {index}", body="不可变更")
                for index, parent in enumerate((news, other))]

    def test_generic_inline_filters_content_type_and_parent_id(self):
        foreign = self.foreign_notes()
        response = self.client.get(self.change_url)
        note = response.context["inline_admin_formsets"][1].formset
        self.assertEqual(list(note.get_queryset()), [self.note])
        for item in foreign:
            self.assertNotContains(response, item.title)

    def test_forged_generic_inline_id_and_delete_cannot_change_another_parent(self):
        for item in self.foreign_notes():
            for deleting in (False, True):
                with self.subTest(parent_type=item.content_type.model, deleting=deleting):
                    original = ContentNote.objects.values().get(pk=item.pk)
                    data = self.data(**{f"{NOTE_PREFIX}-0-id": str(item.pk), f"{NOTE_PREFIX}-0-body": "伪造更改"})
                    if deleting:
                        data[f"{NOTE_PREFIX}-0-DELETE"] = "on"
                    response = self.client.post(self.change_url, data)
                    self.assertEqual(response.status_code, 302)
                    self.assertEqual(ContentNote.objects.values().get(pk=item.pk), original)
                    self.note.refresh_from_db()
                    self.assertEqual(self.note.body, "原始协作说明")
        self.assertEqual(ContentNote.objects.count(), 3)

    def test_forged_stacked_inline_id_and_delete_cannot_change_another_collection(self):
        other = ProductCollection.objects.create(title="其他专题", starts_on=date(2026, 9, 24), ends_on=date(2026, 9, 30))
        stage = CollectionStage.objects.create(collection=other, title="其他阶段", position=1,
                                               owner=self.owner, due_on=date(2026, 9, 25))
        original = CollectionStage.objects.values().get(pk=stage.pk)
        for deleting in (False, True):
            data = self.data(**{"stages-0-id": str(stage.pk), "stages-0-title": "伪造阶段"})
            if deleting:
                data["stages-0-DELETE"] = "on"
            self.assertEqual(self.client.post(self.change_url, data).status_code, 302)
            self.assertEqual(CollectionStage.objects.values().get(pk=stage.pk), original)
            self.assertTrue(CollectionStage.objects.filter(pk=self.stage.pk).exists())

    def test_parent_date_and_featured_selection_errors_are_field_bound(self):
        for overrides, field in (({"ends_on": "2026-09-23"}, "ends_on"),
                                 ({"products": [str(self.other_product.pk)]}, "featured_product")):
            with self.subTest(field=field):
                response = self.client.post(self.change_url, self.data(**overrides))
                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context["adminform"].form.errors)
                self.collection.refresh_from_db()
                self.assertEqual(self.collection.title, "秋日专题")

    def test_view_permissions_expose_native_entry_without_editing_or_save_as(self):
        self.staff.user_permissions.add(*Permission.objects.filter(content_type__app_label="catalog",
            codename__in=["view_productcollection", "view_collectionstage", "view_contentnote"]))
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("admin:index")), self.list_url)
        response = self.client.get(self.change_url)
        self.assertContains(response, "原始协作说明")
        self.assertNotContains(response, 'name="_saveasnew"')
        self.assertNotContains(response, 'name="stages-0-DELETE"')
        self.assertEqual(self.client.post(self.change_url, self.data()).status_code, 403)
        self.assertEqual(self.client.post(self.change_url, self.data(_saveasnew="Save as new")).status_code, 403)

    def test_collection_permission_does_not_authorize_inline_mutations(self):
        self.staff.user_permissions.add(*Permission.objects.filter(content_type__app_label="catalog",
            codename__in=["view_productcollection", "change_productcollection", "view_collectionstage", "view_contentnote"]))
        self.client.force_login(self.staff)
        data = self.data(**{"stages-0-title": "未授权阶段", "stages-0-DELETE": "on",
                            f"{NOTE_PREFIX}-0-body": "未授权备注", f"{NOTE_PREFIX}-0-DELETE": "on"})
        self.assertEqual(self.client.post(self.change_url, data).status_code, 302)
        self.stage.refresh_from_db()
        self.note.refresh_from_db()
        self.assertEqual(self.stage.title, "资料复核")
        self.assertEqual(self.note.body, "原始协作说明")


class CollectionSeedTests(TestCase):
    @override_settings(DEBUG=True)
    def test_seed_reuses_real_products_and_preserves_edits_and_deleted_children(self):
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(ProductCollection.objects.count(), 2)
        self.assertEqual(CollectionStage.objects.count(), 4)
        self.assertEqual(ContentNote.objects.count(), 2)
        for collection in ProductCollection.objects.all():
            self.assertEqual(collection.products.count(), 2)
            self.assertIn(collection.featured_product, collection.products.all())
            self.assertTrue(collection.stages.first().owner.member_code.startswith("NOVA-DEMO-"))
        collection = ProductCollection.objects.get(pk=910001)
        collection.title = "用户改过的专题"
        collection.save()
        collection.products.clear()
        collection.stages.all().delete()
        collection.notes.all().delete()
        self.assertEqual(seed_collections(), {"collections": 0, "collection_stages": 0, "content_notes": 0})
        collection.refresh_from_db()
        self.assertEqual(collection.title, "用户改过的专题")
        self.assertFalse(collection.products.exists())
        self.assertFalse(collection.stages.exists())
        self.assertFalse(collection.notes.exists())

    def test_seed_skips_missing_related_records(self):
        self.assertEqual(seed_collections(), {"collections": 0, "collection_stages": 0, "content_notes": 0})
        self.assertFalse(ProductCollection.objects.exists())
