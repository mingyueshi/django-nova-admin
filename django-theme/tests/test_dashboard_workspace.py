from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings
from django.urls import reverse

from nova_admin.preferences import SESSION_KEY


class DashboardWorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_user(username="dashboard-workspace", is_staff=True)
        cls.staff.user_permissions.add(Permission.objects.get(
            content_type__app_label="catalog", codename="view_product",
        ))

    def setUp(self):
        self.client.force_login(self.staff)
        self.url = reverse("admin:index")

    def test_not_loaded_by_default_or_on_other_pages(self):
        self.assertNotContains(self.client.get(self.url), "nova_admin/dashboard-workspace.css")
        with override_settings(NOVA_ADMIN_DASHBOARD_LAYOUT="workspace"):
            self.assertNotContains(self.client.get(reverse("admin:catalog_product_changelist")), "nova_admin/dashboard-workspace.css")

    @override_settings(NOVA_ADMIN_DASHBOARD_LAYOUT="workspace")
    def test_works_with_native_application_registry_and_recent_actions(self):
        response = self.client.get(self.url)
        self.assertContains(response, "nova_admin/dashboard-workspace.css", count=1)
        soup = BeautifulSoup(response.content, "html.parser")
        self.assertIn("nova-dashboard-workspace", soup.body["class"])
        directory = soup.select_one("#content-main")
        self.assertIsNotNone(directory.select_one('a[href="/admin/catalog/product/"]'))
        self.assertIsNone(directory.select_one('a[href="/admin/catalog/product/add/"]'))
        self.assertIsNone(directory.select_one('a[href^="/admin/auth/"]'))
        self.assertIsNotNone(soup.select_one("#content-related #recent-actions-module"))

    @override_settings(NOVA_ADMIN_DASHBOARD_LAYOUT="workspace")
    def test_native_mode_and_disabled_theme_do_not_load_workspace(self):
        session = self.client.session
        session[SESSION_KEY] = "native"
        session.save()
        response = self.client.get(self.url)
        self.assertNotContains(response, "nova_admin/dashboard-workspace.css")
        self.assertNotContains(response, "nova-dashboard-workspace")
        session[SESSION_KEY] = "light"
        session.save()
        with override_settings(NOVA_ADMIN_ENABLED=False):
            response = self.client.get(self.url)
            self.assertNotContains(response, "nova_admin/dashboard-workspace.css")
            self.assertNotContains(response, "nova-dashboard-workspace")
