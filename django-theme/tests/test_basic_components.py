"""Semantic submission, accessible field relationships and sensitive-value contracts."""
from copy import deepcopy
from datetime import date, datetime, timezone as datetime_timezone

from bs4 import BeautifulSoup
from django import forms
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.template import Context, Template, TemplateSyntaxError
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase
from django.utils import timezone, translation
from django.utils.safestring import mark_safe


def render_tag(source, **context):
    return BeautifulSoup(Template("{% load nova_components %}" + source).render(Context(context)), "html.parser")


def render_field(field, readonly=False):
    return render_tag("{% nova_field field readonly=readonly %}", field=field, readonly=readonly)


class ButtonComponentTests(SimpleTestCase):
    def test_variants_sizes_and_default_type_keep_native_buttons(self):
        for variant in ("primary", "secondary", "danger", "text"):
            for size in ("regular", "compact"):
                with self.subTest(variant=variant, size=size):
                    soup = render_tag('{% nova_button "Proceed" variant=variant size=size %}', variant=variant, size=size)
                    self.assertEqual(soup.button["type"], "button")
                    self.assertIn("nova-workspace__button--" + variant, soup.button["class"])
                    self.assertEqual("nova-workspace__button--compact" in soup.button["class"], size == "compact")
                    self.assertEqual(soup.button.get_text(), "Proceed")
                    self.assertFalse(soup.select("script, a"))

    def test_loading_preserves_submitter_name_zero_value_and_form(self):
        soup = render_tag('{% nova_button "Approve" type="submit" loading=True name="decision" value=zero id="submit-action" form="approval" %}', zero=0)
        self.assertEqual({name: soup.button[name] for name in ("type", "name", "value", "id", "form", "aria-busy")},
                         {"type": "submit", "name": "decision", "value": "0", "id": "submit-action", "form": "approval", "aria-busy": "true"})
        self.assertNotIn("disabled", soup.button.attrs)
        disabled = render_tag('{% nova_button "Approve" type="submit" loading=True disabled=True name="decision" value="" %}')
        self.assertIn("disabled", disabled.button.attrs)
        self.assertEqual(disabled.button["value"], "")

    def test_text_and_attributes_escape_even_explicit_safe_strings(self):
        hostile = mark_safe('<img src=x onerror="alert(1)"> & "')
        soup = render_tag('{% nova_button text name=text value=text id=text form=text extra_class=text %}', text=hostile)
        self.assertEqual(soup.button.get_text(), hostile)
        for name in ("name", "value", "id", "form"):
            self.assertEqual(soup.button[name], hostile)
        self.assertFalse(soup.select("img, script"))
        self.assertFalse(any(name.startswith("on") for name in soup.button.attrs))

    def test_links_keep_only_safe_root_or_query_urls(self):
        for href in ("/admin/?q=0&next=two", "?q=a%2Bb&status=active"):
            self.assertEqual(render_tag('{% nova_button "Open" href=href %}', href=href).a["href"], href)
        for href in ("https://example.com", "//example.com", "javascript:alert(1)", "data:text/html,x", "/\\example.com", "/path\nnext", "relative/path", ""):
            with self.subTest(href=href):
                anchor = render_tag('{% nova_button "Open" href=href %}', href=href).a
                self.assertNotIn("href", anchor.attrs)
                self.assertEqual(anchor["aria-disabled"], "true")
        anchor = render_tag('{% nova_button "Open" href="/admin/" disabled=True loading=True %}').a
        self.assertNotIn("href", anchor.attrs)
        self.assertEqual(anchor["role"], "link")
        self.assertEqual(anchor["aria-busy"], "true")

    def test_icon_only_has_accessible_label_and_decorative_bundled_svg(self):
        soup = render_tag('{% nova_button label icon="lucide:check" icon_only=True %}', label='Confirm "A" & B')
        self.assertEqual(soup.button["aria-label"], 'Confirm "A" & B')
        self.assertEqual(soup.svg["aria-hidden"], "true")
        self.assertFalse(soup.svg.has_attr("aria-label"))
        with self.assertRaisesRegex(ValueError, "accessible label"):
            render_tag('{% nova_button " " icon="lucide:check" icon_only=True %}')
        with self.assertRaisesRegex(ValueError, "bundled icon"):
            render_tag('{% nova_button "Confirm" icon="<svg onload=bad>" icon_only=True %}')

    def test_unknown_options_and_event_attributes_are_not_public_api(self):
        for argument in ('variant="unknown"', 'size="huge"', 'type="danger"'):
            with self.subTest(argument=argument), self.assertRaises(ValueError):
                render_tag('{% nova_button "Go" ' + argument + ' %}')
        with self.assertRaises(TemplateSyntaxError):
            render_tag('{% nova_button "Go" onclick="alert(1)" %}')


class FieldComponentTests(SimpleTestCase):
    def test_prefixed_widget_value_name_id_and_native_validation_are_preserved(self):
        class Form(forms.Form):
            count = forms.IntegerField(min_value=0, label="Quantity", help_text="Use a whole number.")
        form = Form({"row-2-count": "-1"}, prefix="row-2")
        soup = render_field(form["count"])
        control = soup.input
        self.assertEqual((control["type"], control["name"], control["id"], control["value"]),
                         ("number", "row-2-count", "id_row-2-count", "-1"))
        self.assertEqual(soup.label["for"], control["id"])
        self.assertEqual(control["aria-invalid"], "true")
        self.assertEqual(control["aria-describedby"].split(), ["id_row-2-count_helptext", "id_row-2-count_error"])
        self.assertTrue(soup.select_one(".nova-field-invalid"))
        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors.as_data()["count"][0].code, "min_value")

    def test_zero_and_special_character_values_remain_data(self):
        class Form(forms.Form):
            count = forms.IntegerField(initial=0)
            text = forms.CharField(widget=forms.Textarea, initial='<script>"&</script>')
        form = Form(prefix="values")
        self.assertEqual(render_field(form["count"]).input["value"], "0")
        text = render_field(form["text"])
        self.assertEqual(text.textarea.get_text().lstrip("\n"), '<script>"&</script>')
        self.assertFalse(text.select("script"))

    def test_host_descriptions_merge_with_help_errors_and_deduplicate_without_mutation(self):
        class Form(forms.Form):
            title = forms.CharField(help_text="Help", widget=forms.TextInput(attrs={
                "id": "custom-title", "class": "host-input", "aria-describedby": "custom-title host-hint host-hint custom-title_helptext",
            }))
        form = Form({"title": ""})
        attrs = deepcopy(form.fields["title"].widget.attrs)
        soup = render_field(form["title"])
        self.assertEqual(soup.label["for"], "custom-title")
        self.assertEqual(soup.input["aria-describedby"].split(), ["host-hint", "custom-title_helptext", "custom-title_error"])
        self.assertTrue(soup.select_one("#custom-title_helptext"))
        self.assertTrue(soup.select_one("#custom-title_error"))
        self.assertEqual(form.fields["title"].widget.attrs, attrs)
        self.assertEqual(form["title"].errors.field_id, "id_title")
        self.assertIn("host-input", soup.input["class"])

    def test_fieldset_host_descriptions_are_preserved_without_self_references_or_mutation(self):
        class Form(forms.Form):
            mode = forms.ChoiceField(choices=[("a", "A"), ("b", "B")], help_text="Help", widget=forms.RadioSelect(attrs={
                "id": "custom-mode", "aria-describedby": "custom-mode host-hint host-hint",
            }))
        form = Form({"mode": ""})
        attrs = deepcopy(form.fields["mode"].widget.attrs)
        soup = render_field(form["mode"])
        self.assertEqual(soup.fieldset["aria-describedby"].split(), ["host-hint", "custom-mode_helptext", "custom-mode_error"])
        for control in soup.select("input"):
            self.assertEqual(control["aria-describedby"], "host-hint")
            self.assertEqual(control["aria-invalid"], "true")
        self.assertTrue(soup.select_one("#custom-mode_helptext"))
        self.assertTrue(soup.select_one("#custom-mode_error"))
        self.assertEqual(form.fields["mode"].widget.attrs, attrs)

    def test_trusted_django_help_markup_keeps_native_contract(self):
        class Form(forms.Form):
            title = forms.CharField(help_text='See <a href="/guide/">the guide</a>.')
        soup = render_field(Form()["title"])
        self.assertEqual(soup.select_one(".helptext a")["href"], "/guide/")

    def test_plain_form_required_marker_is_visible_once_and_does_not_change_required_semantics(self):
        class Form(forms.Form):
            title = forms.CharField(label="Title")
            agreed = forms.BooleanField(label="Agree")
            choice = forms.ChoiceField(choices=[("a", "A"), ("b", "B")], widget=forms.RadioSelect)
            optional = forms.CharField(required=False)
            disabled = forms.CharField(disabled=True, initial="Fixed")
        form = Form()
        for name in ("title", "agreed", "choice"):
            with self.subTest(name=name):
                soup = render_field(form[name])
                marker = soup.select(".nova-workspace__required")
                self.assertEqual(len(marker), 1)
                self.assertEqual(marker[0].get_text(), "*")
                self.assertEqual(marker[0]["aria-hidden"], "true")
                self.assertIn(marker[0].parent.name, ("label", "legend"))
                self.assertTrue(soup.select("[required]"))
        for name in ("optional", "disabled"):
            self.assertFalse(render_field(form[name]).select(".nova-workspace__required"))
        self.assertTrue(form.fields["title"].required)
        self.assertFalse(form.fields["optional"].required)

    def test_checkbox_radio_and_multi_checkbox_keep_native_option_labels(self):
        class Form(forms.Form):
            enabled = forms.BooleanField(required=False, initial=True)
            mode = forms.ChoiceField(choices=[("a", "Alpha"), ("b", "Beta")], widget=forms.RadioSelect,
                                     help_text="Pick a mode.")
            topics = forms.MultipleChoiceField(choices=[("x", "X"), ("y", "Y")], widget=forms.CheckboxSelectMultiple)
        form = Form({"p-enabled": "on", "p-mode": "b", "p-topics": ["x", "y"]}, prefix="p")
        enabled = render_field(form["enabled"])
        self.assertEqual(enabled.input["type"], "checkbox")
        self.assertTrue(enabled.input.has_attr("checked"))
        self.assertEqual(enabled.label["for"], enabled.input["id"])
        wrapper = enabled.select_one(".nova-workspace__field--checkbox")
        self.assertIsNotNone(wrapper)
        self.assertEqual([child.name for child in wrapper.find_all(recursive=False)][:2], ["input", "label"])
        for name, kind in (("mode", "radio"), ("topics", "checkbox")):
            with self.subTest(name=name):
                soup = render_field(form[name])
                self.assertFalse(soup.select(".nova-workspace__field--checkbox"))
                self.assertTrue(soup.fieldset.legend)
                self.assertFalse(soup.legend.has_attr("for"))
                controls = soup.select(f'input[type="{kind}"]')
                self.assertEqual(len(controls), 2)
                for control in controls:
                    self.assertTrue(soup.find("label", attrs={"for": control["id"]}))
                    self.assertEqual(control["name"], "p-" + name)
                if name == "mode":
                    self.assertIn("id_p-mode_helptext", soup.fieldset["aria-describedby"].split())

    def test_disabled_auto_ids_do_not_create_dangling_labels(self):
        class Form(forms.Form):
            text = forms.CharField(help_text="Help")
            radio = forms.ChoiceField(choices=[("a", "A")], widget=forms.RadioSelect, help_text="Choice help")
        form = Form(auto_id=False)
        soup = render_field(form["text"])
        self.assertFalse(soup.select("label[for]"))
        self.assertNotIn("id", soup.input.attrs)
        for reference in soup.input["aria-describedby"].split():
            self.assertIsNotNone(soup.find(id=reference))
        radio = render_field(form["radio"])
        self.assertTrue(radio.fieldset.legend)
        self.assertFalse(radio.select("label[for], legend[for]"))

    def test_hidden_fields_have_no_visible_wrapper_and_keep_errors(self):
        class Form(forms.Form):
            token = forms.CharField(widget=forms.HiddenInput, min_length=5)
        form = Form({"signed-token": "bad"}, prefix="signed", auto_id=False)
        soup = render_field(form["token"])
        self.assertEqual((soup.input["type"], soup.input["name"], soup.input["value"]), ("hidden", "signed-token", "bad"))
        self.assertFalse(soup.select(".nova-workspace__field, label, fieldset"))
        self.assertTrue(soup.select_one(".errorlist"))
        self.assertEqual(len(soup.select('input[name="signed-token"]')), 1)

    def test_compound_widgets_and_passwords_are_copied_before_rendering(self):
        widget = forms.MultiWidget([forms.TextInput(attrs={"class": "host"}),
                                    forms.PasswordInput(render_value=True, attrs={"value": "attribute-secret"})])
        form = forms.Form()
        form.fields["pair"] = forms.MultiValueField(
            fields=[forms.CharField(), forms.CharField(required=False)], require_all_fields=False,
            widget=widget, initial=["Visible", "password-secret"], show_hidden_initial=True,
        )
        before = [deepcopy(item.attrs) for item in form.fields["pair"].widget.widgets]
        soup = render_field(form["pair"])
        self.assertEqual([item["name"] for item in soup.select("input")], ["pair_0", "pair_1"])
        self.assertEqual(soup.select_one('input[name="pair_0"]')["value"], "Visible")
        self.assertNotIn("value", soup.select_one('input[type="password"]').attrs)
        self.assertNotIn("secret", str(soup))
        self.assertEqual([item.attrs for item in form.fields["pair"].widget.widgets], before)
        self.assertTrue(form.fields["pair"].widget.widgets[1].render_value)
        self.assertTrue(form.fields["pair"].show_hidden_initial)

    def test_password_render_value_and_hidden_initial_never_leak_initial_or_posted_secrets(self):
        class Form(forms.Form):
            password = forms.CharField(widget=forms.PasswordInput(render_value=True, attrs={"value": "attr-secret"}),
                                       initial="initial-secret", show_hidden_initial=True)
        for form in (Form(), Form({"password": "posted-secret", "initial-password": "hidden-secret"})):
            with self.subTest(bound=form.is_bound):
                soup = render_field(form["password"])
                self.assertEqual(len(soup.select("input")), 1)
                self.assertEqual(soup.input["type"], "password")
                self.assertNotIn("value", soup.input.attrs)
                self.assertNotIn("secret", str(soup))
                self.assertTrue(form.fields["password"].widget.render_value)
                self.assertEqual(form.fields["password"].widget.attrs["value"], "attr-secret")

    def test_file_input_keeps_native_type_without_prefilled_content(self):
        class Form(forms.Form):
            document = forms.FileField(widget=forms.ClearableFileInput(attrs={"value": "path-secret"}))
        upload = SimpleUploadedFile("private.txt", b"file-content-secret")
        form = Form(files={"document": upload})
        soup = render_field(form["document"])
        self.assertEqual((soup.input["type"], soup.input["name"]), ("file", "document"))
        self.assertNotIn("value", soup.input.attrs)
        self.assertNotIn("secret", str(soup))
        self.assertTrue(form.is_valid())
        self.assertIs(form.cleaned_data["document"], upload)

    def test_readonly_requires_disabled_and_does_not_change_server_validation(self):
        class Form(forms.Form):
            plan = forms.ChoiceField(choices=[("a", "Plan A"), ("b", "Plan B")], initial="a", disabled=True)
            editable = forms.CharField()
        form = Form({"plan": "b", "editable": "new"})
        soup = render_field(form["plan"], readonly=True)
        self.assertEqual(soup.select_one(".nova-workspace__readonly").get_text(), "Plan A")
        self.assertFalse(soup.select("input, select, textarea, label[for], .nova-workspace__required"))
        self.assertEqual(soup.select_one('[role="group"]')["aria-labelledby"], soup.select_one(".nova-workspace__readonly-label")["id"])
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data, {"plan": "a", "editable": "new"})
        with self.assertRaisesRegex(ValueError, "disabled=True"):
            render_field(form["editable"], readonly=True)
        self.assertFalse(form.fields["editable"].disabled)
        with self.assertRaisesRegex(TypeError, "BoundField"):
            render_field("not a field")

    def test_readonly_choice_labels_booleans_dates_and_zero_are_display_values(self):
        class Form(forms.Form):
            plan = forms.MultipleChoiceField(choices=[("Group", [("a", "Alpha"), ("b", "Beta")])], initial=["b"], disabled=True)
            enabled = forms.BooleanField(initial=False, required=False, disabled=True)
            unknown = forms.NullBooleanField(initial=None, disabled=True)
            amount = forms.IntegerField(initial=0, disabled=True)
            day = forms.DateField(initial=date(2026, 12, 2), disabled=True)
            moment = forms.DateTimeField(initial=datetime(2026, 12, 2, 0, 30, tzinfo=datetime_timezone.utc), disabled=True)
        form = Form()
        with translation.override("en"), timezone.override("Asia/Shanghai"):
            values = {name: render_field(form[name], readonly=True).select_one(".nova-workspace__readonly").get_text() for name in form.fields}
        self.assertEqual({name: values[name] for name in ("plan", "enabled", "unknown", "amount")},
                         {"plan": "Beta", "enabled": "No", "unknown": "Unknown", "amount": "0"})
        self.assertIn("Dec. 2, 2026", values["day"])
        self.assertIn("8:30", values["moment"])

    def test_readonly_never_stringifies_password_or_file_values(self):
        class Sensitive:
            def __str__(self):
                raise AssertionError("Sensitive value must not be stringified")
        form = forms.Form()
        form.fields["password"] = forms.CharField(widget=forms.PasswordInput(render_value=True), initial=Sensitive(), disabled=True)
        form.fields["document"] = forms.FileField(initial=Sensitive(), disabled=True)
        for name in form.fields:
            soup = render_field(form[name], readonly=True)
            self.assertEqual(soup.select_one(".nova-workspace__readonly").get_text(), "—")
            self.assertFalse(soup.select("input, a"))

    def test_form_fragment_renders_hidden_errors_and_non_field_errors_once_without_form_or_csrf(self):
        class Form(forms.Form):
            token = forms.CharField(widget=forms.HiddenInput, min_length=5)
            title = forms.CharField()

            def clean(self):
                super().clean()
                raise ValidationError("Cross-field conflict")
        form = Form({"approval-token": "bad", "approval-title": "Plan"}, prefix="approval")
        html = render_to_string("nova_admin/components/form.html", {"form": form})
        soup = BeautifulSoup(html, "html.parser")
        self.assertEqual(len(soup.select('input[name="approval-token"]')), 1)
        self.assertEqual(len(soup.select("#id_approval-token_error")), 1)
        self.assertEqual(len(soup.select(".errorlist.nonfield")), 1)
        self.assertEqual(len(soup.select('.nova-form-grid input[name="approval-title"]')), 1)
        self.assertFalse(soup.select('form, input[name="csrfmiddlewaretoken"]'))

    def test_assets_are_opt_in_css_only_and_preserve_nonce(self):
        for active in (False, None):
            self.assertEqual(render_to_string("nova_admin/components/assets.html", {"nova_admin_active": active}).strip(), "")
        soup = BeautifulSoup(render_to_string("nova_admin/components/assets.html", {
            "nova_admin_active": True, "csp_nonce": 'quoted"nonce',
        }), "html.parser")
        self.assertEqual([tag["href"] for tag in soup.select("link")], ["/static/nova_admin/workspace.css?v=4"])
        self.assertEqual(soup.link["nonce"], 'quoted"nonce')
        self.assertFalse(soup.select("script, style"))


class ModelChoiceComponentTests(TestCase):
    def test_readonly_model_choices_show_labels_instead_of_ids_and_escape_values(self):
        first = Group.objects.create(name="First group")
        second = Group.objects.create(name="<b>Second group</b>")
        form = forms.Form()
        form.fields["owner"] = forms.ModelChoiceField(Group.objects.all(), initial=second, disabled=True)
        form.fields["audience"] = forms.ModelMultipleChoiceField(Group.objects.order_by("pk"), initial=[first, second], disabled=True)
        owner = render_field(form["owner"], readonly=True)
        audience = render_field(form["audience"], readonly=True)
        self.assertEqual(owner.select_one(".nova-workspace__readonly").get_text(), second.name)
        self.assertEqual(audience.select_one(".nova-workspace__readonly").get_text(), "First group, <b>Second group</b>")
        self.assertFalse(owner.select("b, input, select"))
        self.assertFalse(audience.select("b, input, select"))
