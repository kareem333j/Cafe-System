import os
import secrets
from pathlib import Path

from django.contrib.auth.models import User
from django.test import LiveServerTestCase, override_settings
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice
from playwright.sync_api import Route, expect, sync_playwright

from core.src.modules.identity.models import ManagementGrant
from core.src.modules.tenancy.models import Tenant


@override_settings(ROOT_URLCONF="api.pos_urls", STATIC_URL="/static/")
class ManagementBrowser(LiveServerTestCase):
    def test_setup(self) -> None:
        password = secrets.token_urlsafe()
        user = User.objects.create_user("owner", password=password)
        device = TOTPDevice(user=user, confirmed=True)
        device.save()
        tenant = Tenant.objects.create(name="Cafe")
        ManagementGrant.objects.create(user=user, tenant=tenant, owner=True)
        with sync_playwright() as p:
            edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
            browser = p.chromium.launch(
                executable_path=os.getenv("POS_BROWSER_PATH")
                or (str(edge) if edge.is_file() else None)
            )
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                page.set_default_timeout(5000)
                page.goto(self.live_server_url + "/manage/")
                page.locator("[name=username]").fill("owner")
                page.locator("[name=password]").fill(password)
                page.locator("[name=token]").fill(f"{totp(device.bin_key):06d}")
                page.keyboard.press("Enter")
                page.get_by_role("button", name="تعديل الاسم").click()
                page.locator("[name=tenant]").fill("فنجان ووشّ")
                page.get_by_role("button", name="حفظ اسم المنشأة").click()
                expect(page.locator("header")).to_contain_text("فنجان")
                for field, value in [
                    ("name", "الدقي"),
                    ("address", "شارع التحرير، الجيزة"),
                    ("opens", "08:00"),
                    ("closes", "02:00"),
                    ("day_start", "04:00"),
                    ("closed", "2027-01-01"),
                ]:
                    page.locator(f"[name={field}]").fill(value)
                page.locator(".dates button").click()

                def drop_response(route: Route) -> None:
                    response = route.fetch()
                    self.assertEqual(response.status, 200)
                    route.abort()

                page.route("**/api/v1/management/*/", drop_response, times=1)
                page.locator("header button").click()
                expect(page.locator(".notice")).to_contain_text("غير مؤكد")
                page.locator(".notice button").click()
                expect(page.locator(".good")).to_be_visible()
                page.reload()
                expect(page.locator("aside .selected")).to_have_count(1)
                expect(
                    page.locator("aside button").filter(has_text="الدقي")
                ).to_have_count(1)
                expect(page.locator("[name=name]")).to_have_value("الدقي")
                expect(page.locator("[name=closes]")).to_have_value("02:00")
                expect(page.locator(".chip")).to_contain_text("2027-01-01")
                page.evaluate("document.fonts.ready")
                if os.getenv("ADMIN_CAPTURE") == "1":
                    output = Path(__file__).resolve().parents[2] / "docs/design/admin"
                    output.mkdir(exist_ok=True)
                    page.screenshot(path=output / "setup.png", full_page=True)
                page.set_viewport_size({"width": 390, "height": 844})
                self.assertTrue(
                    page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                )
                page.locator(".exit").click()
                expect(page.locator("[name=username]")).to_be_visible()
            finally:
                browser.close()
