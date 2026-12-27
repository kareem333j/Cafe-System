import os
import secrets
from collections.abc import Callable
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
                page.locator("aside button").filter(has_text="إضافة فرع").click()
                for field, value in [
                    ("name", "المعادي"),
                    ("address", "شارع النيل"),
                    ("opens", "08:00"),
                    ("closes", "02:00"),
                    ("day_start", "04:00"),
                ]:
                    page.locator(f"[name={field}]").fill(value)
                page.locator("header button").click()
                expect(page.locator("aside .selected")).to_contain_text("المعادي")
                page.reload()
                page.locator("aside button").filter(has_text="الدقي").click()

                def click(label: str) -> None:
                    page.get_by_role("button", name=label, exact=True).click()

                click("منيو الفرع")
                page.locator("[name=category]").fill("قهوة باردة")
                click("إضافة قسم")
                click("＋ إضافة صنف")
                for field, value in [("product", "آيس لاتيه"), ("price", "٦٠٫٥٠")]:
                    page.locator(f"[name={field}]").fill(value)
                page.locator("[name=image]").select_option("latte")
                expect(page.locator(".picture img")).to_have_count(3)
                page.locator(".picture img").last.scroll_into_view_if_needed()
                page.wait_for_function(
                    "Array.from(document.images).every(i=>i.naturalWidth>0 && getComputedStyle(i).objectFit==='contain')"
                )
                click("＋ إضافة حجم")
                click("＋ إضافة اختيار")
                for field, value in [
                    ("size", "كبير"),
                    ("sizePrice", "75"),
                    ("extra", "شوت"),
                    ("extraPrice", "10"),
                ]:
                    page.locator(f"[name={field}]").fill(value)
                click("حفظ")
                expect(page.locator("article")).to_contain_text("75.00")
                click("نسخ لفرع آخر")
                other = page.locator("[name=destination] option").last.get_attribute(
                    "value"
                )
                assert other
                page.locator("[name=destination]").select_option(other)
                page.locator("[name=sizePrice]").fill("88")
                page.route("**/catalog/*/", drop_response, times=1)
                click("حفظ النسخة")
                click("إعادة المحاولة")
                expect(page.locator("[role=status]")).to_contain_text("المعادي")
                expect(page.locator("article")).to_contain_text("75.00")
                for value, label in [
                    ("unavailable", "غير متاح"),
                    ("sold_out", "نفد حاليًا"),
                    ("hidden", ""),
                ]:
                    page.locator("article select").select_option(value)
                    click("معاينة العميل")
                    expect(page.locator("h1")).to_contain_text("معاينة العميل")
                    if label:
                        expect(page.locator("article")).to_contain_text(label)
                    else:
                        expect(page.locator("article")).to_have_count(0)
                    click("إدارة المنيو")
                    expect(page.locator("article select")).to_have_value(value)
                page.locator("aside input").fill(str(other))
                click("فتح")
                expect(page.locator("article")).to_have_count(1)
                expect(page.locator("article")).to_contain_text("88.00")
                expect(page.locator("article select")).to_have_value("available")
                if os.getenv("MENU_CAPTURE") == "1":
                    page.evaluate("document.fonts.ready")
                    page.screenshot(
                        path=Path(__file__).resolve().parents[2]
                        / "docs/design/admin/catalog.png",
                        full_page=True,
                    )
                page.set_viewport_size({"width": 390, "height": 844})
                self.assertTrue(
                    page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                )
                click("تعديل")
                self.assertTrue(
                    page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                )
                for asset, w, h in [
                    ("croissant", 80, 240),
                    ("cheesecake", 240, 80),
                    ("cappuccino", 160, 160),
                ]:

                    def make_handler(
                        width: int, height: int
                    ) -> Callable[[Route], None]:
                        def serve_image(route: Route) -> None:
                            route.fulfill(
                                content_type="image/svg+xml",
                                body=f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"><rect width="100%" height="100%" fill="orange" opacity=".45"/></svg>',
                            )

                        return serve_image

                    synthetic = make_handler(w, h)
                    page.route(f"**/media/{asset}-*.webp", synthetic)
                    page.locator("[name=image]").select_option(asset)
                    expect(page.locator(".samples img")).to_have_count(3)
                    for img in page.locator(".samples img").all():
                        img.scroll_into_view_if_needed()
                        img.evaluate("i=>i.decode()")
                        self.assertAlmostEqual(
                            img.evaluate("i=>i.naturalWidth/i.naturalHeight"),
                            w / h,
                            places=2,
                        )
                        self.assertTrue(
                            img.evaluate(
                                "i=>getComputedStyle(i).objectFit==='contain' && i.clientHeight===i.clientWidth"
                            )
                        )
                    page.locator("[name=image]").select_option("")
                    page.unroute(f"**/media/{asset}-*.webp", synthetic)
                click("إلغاء")
                page.locator(".exit").click()
                expect(page.locator("[name=username]")).to_be_visible()
            finally:
                browser.close()
