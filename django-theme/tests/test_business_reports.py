from datetime import timedelta
from decimal import Decimal
from io import StringIO

from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from operations.models import BusinessReport, DemoSite, PaymentReceipt, ReportLine, SaleOrder, SiteGroup, TopUp
from operations.payments import reconcile_receipt
from operations.reports import refresh_report, report_bounds


@override_settings(DEBUG=True)
class BusinessReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())
        cls.user = get_user_model().objects.create_superuser("report-manager")

    def setUp(self):
        self.client.force_login(self.user)
        self.day = BusinessReport.objects.filter(period="day").latest("start")
        self.lake = DemoSite.objects.get(domain="lakeside.example.test")
        self.east = self.lake.group
        self.month = BusinessReport.objects.get(period="month", start=self.day.start.replace(day=1))

    def show(self, report):
        return self.client.get(reverse("admin:operations_businessreport_change", args=[report.pk]))

    def test_cross_month_order_and_site_group_subtotals_link_to_exact_source(self):
        previous = BusinessReport.objects.filter(period="month").earliest("start")
        last_month = previous.lines.get(site=self.lake)
        self.assertEqual((last_month.topup_amount, last_month.order_count, last_month.paid_count), (180, 1, 0))
        current = self.month.lines.get(site=self.lake)
        self.assertEqual((current.topup_amount, current.order_count, current.paid_count,
                          current.paid_amount, current.delivery_count), (80, 1, 1, 73, 1))
        response = self.show(self.month)
        self.assertContains(response, "华东门店组小计")
        table = BeautifulSoup(response.content, "html.parser").select_one(".nova-grouped-table table")
        groups = {group.th.get_text(strip=True): group for group in table.select("tbody")}
        east = groups["华东门店组"]
        subtotal = [cell.get_text(strip=True) for cell in east.select("tr:last-child .nova-grouped-table__number")]
        self.assertEqual(subtotal, ["2", "200.00", "2", "2", "109.50", "1", "0", "0", "0.00", "0", "109.50"])
        lake_row = east.find("th", string=self.lake.name).parent
        lake_links = {link.get_text(strip=True): link["href"] for link in lake_row.select("a")}
        expected = {"商城下单": "SO-R1004", "商城付款": "SO-R1002", "商城发货": "SO-R1002", "充值入账": "RC-R1004"}
        for label, number in expected.items():
            orders_page = self.client.get(lake_links[label])
            self.assertEqual(orders_page.status_code, 200)
            self.assertEqual([row.number for row in orders_page.context["cl"].result_list], [number])
        unknown_row = groups["未记录分组"].find("th", string="未记录站点").parent
        order_page = self.client.get(unknown_row.find("a", string="商城付款")["href"])
        self.assertTrue(all(order.site_id is None for order in order_page.context["cl"].result_list))

    def test_transfer_changes_new_orders_only_even_after_report_refresh(self):
        new_group = SiteGroup.objects.get(name="线上直营组")
        DemoSite.objects.filter(pk=self.lake.pk).update(group=new_group)
        sample = TopUp.objects.get(number="RC-R1004")
        placed = self.client.post(reverse("admin:operations_topup_add"), {"number": "MOVE", "site": self.lake.pk,
                                  "account": sample.account_id, "channel": sample.channel_id, "amount": "40.25"})
        self.assertEqual(placed.status_code, 302)
        order = TopUp.objects.get(number="MOVE")
        self.assertEqual(order.site_group_id, new_group.pk)
        receipt = PaymentReceipt.objects.create(order=order, channel=sample.channel, reference="MOVE-OK", amount=order.amount)
        reconcile_receipt(receipt.pk, "cashier")
        receipt2 = PaymentReceipt.objects.create(order=order, channel=sample.channel, reference="MOVE-DUP", amount=order.amount)
        reconcile_receipt(receipt2.pk, "cashier")
        self.assertFalse(self.day.lines.filter(site=self.lake, site_group=new_group).exists())
        refresh_report(self.day.pk, "new-report")
        old = self.day.lines.get(site=self.lake, site_group=self.east)
        new = self.day.lines.get(site=self.lake, site_group=new_group)
        self.assertEqual((old.topup_amount, new.topup_count, new.topup_amount), (80, 1, Decimal("40.25")))
        sale = SaleOrder.objects.get(number="SO-R1002")
        self.assertEqual(sale.site_group_id, self.east.pk)
        filed = self.client.post(reverse("admin:operations_saleorder_add"), {"number": "MOVED-SALE", "site": self.lake.pk,
                                 "account": sale.account_id, "product": sale.product_id, "quantity": 1})
        self.assertEqual(filed.status_code, 302)
        self.assertEqual(SaleOrder.objects.get(number="MOVED-SALE").site_group_id, new_group.pk)
        ids = list(self.day.lines.order_by("pk").values_list("pk", flat=True))
        refresh_report(self.day.pk, "repeat")
        self.assertEqual(ids, list(self.day.lines.order_by("pk").values_list("pk", flat=True)))

    def test_report_boundaries_and_unknown_site_do_not_depend_on_viewer_timezone(self):
        order = TopUp.objects.get(number="RC-R1004")
        start, end = report_bounds(self.day)
        for index, stamp in enumerate((start - timedelta(microseconds=1), start, end - timedelta(microseconds=1), end)):
            TopUp.objects.create(number=f"EDGE-{index}", account=order.account, channel=order.channel,
                                 credited_at=stamp, amount=Decimal("0.12"))
        initial = self.day.lines.get(site=None)
        with timezone.override("America/New_York"):
            refresh_report(self.day.pk, "audit")
        initial_after = self.day.lines.get(site=None)
        self.assertEqual(initial_after.topup_count - initial.topup_count, 2)
        self.assertEqual(initial_after.topup_amount - initial.topup_amount, Decimal("0.24"))

    def test_report_date_normalization_empty_period_and_permissions(self):
        add = reverse("admin:operations_businessreport_add")
        response = self.client.post(add, {"period": "month", "start": "2000-02-29"})
        report = BusinessReport.objects.get(start="2000-02-01", period="month")
        self.assertRedirects(response, reverse("admin:operations_businessreport_change", args=[report.pk]))
        self.assertContains(self.show(report), "所选期间没有")
        self.assertTrue(self.client.post(add, {"period": "month", "start": "2000-02-10"}).context["adminform"].form.errors)
        future = timezone.localdate() + timedelta(days=1)
        self.assertIn("start", self.client.post(add, {"period": "day", "start": future}).context["adminform"].form.errors)
        viewer = get_user_model().objects.create_user("summary-reader", is_staff=True)
        viewer.user_permissions.add(Permission.objects.get(content_type__app_label="operations", codename="view_businessreport"))
        self.client.force_login(viewer)
        response = self.show(self.day)
        self.assertContains(response, "全部站点合计")
        self.assertNotContains(response, "核对原单")
        self.assertNotContains(response, "site__id__exact=")
        self.assertEqual(self.client.get(add).status_code, 403)
        list_url = reverse("admin:operations_businessreport_changelist")
        self.client.post(list_url, {"action": "refresh", "_selected_action": self.day.pk, "index": 0})
        self.day.refresh_from_db()
        self.assertEqual(self.day.generated_by, "初始化")
        viewer.user_permissions.add(Permission.objects.get(content_type__app_label="operations", codename="refresh_businessreport"))
        self.client.post(list_url, {"action": "refresh", "_selected_action": self.day.pk, "index": 0})
        self.day.refresh_from_db()
        self.assertEqual(self.day.generated_by, "summary-reader")

    def test_reseed_preserves_reports_sources_and_regrouping(self):
        self.lake.group = None
        self.lake.save()
        models = (SiteGroup, DemoSite, BusinessReport, ReportLine, SaleOrder, TopUp)
        before = [list(model.objects.order_by("pk").values()) for model in models]
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(before, [list(model.objects.order_by("pk").values()) for model in models])
