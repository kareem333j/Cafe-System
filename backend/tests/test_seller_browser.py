import os
import secrets
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import Permission, User
from django.test import LiveServerTestCase, override_settings
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice
from playwright.sync_api import expect, sync_playwright


@override_settings(
    MIDDLEWARE=["api.device.require_device", *settings.MIDDLEWARE],
    ROOT_URLCONF="api.pos_urls",
    STATIC_URL="/static/",
    DESKTOP_KEYS=("c" * 64,),
)
class SellerBrowser(LiveServerTestCase):
    def test_issue_and_redeem(self) -> None:
        password = secrets.token_urlsafe()
        seller = User.objects.create_user("publisher", password=password)
        seller.user_permissions.add(
            *Permission.objects.filter(
                content_type__app_label="platform",
                codename__in=["manage_subscriptions", "add_activationtrial"],
            )
        )
        device = TOTPDevice(user=seller, confirmed=True)
        device.save()
        with sync_playwright() as p:
            edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
            browser = p.chromium.launch(
                executable_path=os.getenv("POS_BROWSER_PATH")
                or (str(edge) if edge.is_file() else None)
            )
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 840})
                page.set_default_timeout(6000)
                response = page.goto(self.live_server_url + "/control/")
                assert response is not None
                self.assertEqual(
                    response.status, 200, page.locator("body").inner_text()[:180]
                )
                page.locator("[name=username]").fill("publisher")
                page.locator("[name=password]").fill(password)
                page.locator("[name=otp]").fill(f"{totp(device.bin_key):06d}")
                with page.expect_response(
                    lambda r: r.request.method == "POST"
                ) as signin:
                    page.locator("[value=login]").click()
                self.assertEqual(
                    signin.value.status, 302, page.locator("body").inner_text()[:120]
                )
                page.locator("[name=name]").fill("قهوة التحرير")
                page.locator("[name=username]").fill("tahrir.owner")
                page.locator("[value=issue]").click()
                expect(page.locator("#trial-key")).to_have_count(1)
                code = page.locator("#owner-code").inner_text()
                page.locator("a.primary").click()
                page.locator("summary").click()
                for width in (1280, 360):
                    page.set_viewport_size({"width": width, "height": 820})
                    self.assertTrue(
                        page.evaluate(
                            "document.documentElement.scrollWidth <= innerWidth"
                        )
                    )
                page.locator("[name=confirm]").fill("قهوة التحرير")
                page.locator("[name=reason]").fill("ترقية تجريبية")
                page.locator("[value=offer]").click()
                expect(page.locator("summary")).to_contain_text("ترقية معروضة")
                owner = browser.new_page(viewport={"width": 360, "height": 820})
                owner.goto(self.live_server_url + "/control/invite/")
                chosen = secrets.token_urlsafe()
                for name, value in [
                    ("username", "tahrir.owner"),
                    ("code", code),
                    ("password", chosen),
                    ("confirm", chosen),
                ]:
                    owner.locator(f"[name={name}]").fill(value)
                owner.locator("[value=redeem]").click()
                expect(owner.locator("h1")).to_contain_text("الحساب جاهز")
                station = browser.new_page(
                    extra_http_headers={"X-Cafe-Device": "c" * 64}
                )
                station.goto(self.live_server_url + "/manage/")
                station.locator("[name=username]").fill("tahrir.owner")
                station.locator("[name=password]").fill(chosen)
                station.keyboard.press("Enter")
                station.locator(".license-summary button").click(timeout=6000)
                expect(station.locator(".license-summary")).to_contain_text("Pro")
                page.reload()
                expect(page.locator("summary")).to_contain_text("Pro")
                page.locator("[value=logout]").click()
                expect(page.locator("[value=login]")).to_be_visible()
            finally:
                browser.close()
