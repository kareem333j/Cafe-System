import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import connection, transaction
from django.test import LiveServerTestCase, override_settings
from playwright.sync_api import expect, sync_playwright

from core.src.modules.identity.models import BranchAccess
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch, Tenant


@override_settings(ROOT_URLCONF="api.pos_urls", STATIC_URL="/static/")
class PosTests(LiveServerTestCase):
    def test_employee_journey(self) -> None:
        password = secrets.token_urlsafe()
        staff = User.objects.create_user("operator", password=password)
        tenant = Tenant.objects.create(name="فنجان ووشّ")
        other = Tenant.objects.create(name="Other")
        for owner, name in [
            (tenant, "الدقي"),
            (tenant, "المهندسين"),
            (other, "Hidden"),
        ]:
            key = uuid4()
            with transaction.atomic():
                bind_branch(owner.pk, key)
                Branch.objects.create(pk=key, tenant=owner, name=name)
            if owner == tenant:
                BranchAccess.objects.create(
                    user=staff, tenant=owner, branch_id=key, can_read=True
                )
        with sync_playwright() as p:
            edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
            browser = p.chromium.launch(
                executable_path=os.getenv("POS_BROWSER_PATH")
                or (str(edge) if edge.is_file() else None)
            )
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                page.set_default_timeout(5000)

                def capture(name: str) -> None:
                    if os.getenv("POS_CAPTURE") == "1":
                        output = Path(__file__).resolve().parents[2] / "docs/design/pos"
                        output.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=output / (name + ".png"), caret="hide")

                page.goto(self.live_server_url + "/pos/")
                expect(page.locator("#username")).to_be_visible()
                page.evaluate("document.fonts.ready")
                self.assertTrue(
                    page.evaluate('document.fonts.check("16px Alexandria", "الفرع")')
                )
                capture("login")
                page.locator("#username").fill("operator")
                page.keyboard.press("Tab")
                page.keyboard.type("wrong")
                page.keyboard.press("Enter")
                expect(page.locator("#error")).to_contain_text("بيانات")
                page.locator("#password").fill(password)
                page.keyboard.press("Enter")
                expect(page.locator("#branches button")).to_have_count(2)
                expect(page.locator("body")).not_to_contain_text("Hidden")
                capture("branches")
                page.get_by_role("button", name="الدقي", exact=False).click()
                expect(page.locator("#confirmed")).to_contain_text("الدقي")
                capture("confirmed")
                page.reload()
                expect(page.locator("#confirmed")).to_contain_text("الدقي")
                page.locator("#switch").click()
                page.get_by_role("button", name="المهندسين", exact=False).click()
                expect(page.locator("#confirmed")).to_contain_text("المهندسين")
                page.set_viewport_size({"width": 390, "height": 844})
                self.assertTrue(
                    page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                )
                page.context.set_offline(True)
                page.locator("#logout").click()
                expect(page.locator("#error")).to_contain_text("الخروج")
                expect(page.locator("#check")).to_be_hidden()
                page.context.set_offline(False)
                page.locator("#retry").click()
                expect(page.locator("#username")).to_be_visible()
                page.reload()
                expect(page.locator("#username")).to_be_visible()
                page.locator("#username").fill("operator")
                page.locator("#password").fill(password)
                page.keyboard.press("Enter")
                expect(page.locator("#branches button")).to_have_count(2)

                def revoke() -> None:
                    try:
                        BranchAccess.objects.filter(user_id=staff.pk).update(
                            active=False
                        )
                    finally:
                        connection.close()

                with ThreadPoolExecutor(max_workers=1) as pool:
                    pool.submit(revoke).result(timeout=5)
                page.locator("#branches button").first.click()
                expect(page.locator("#username")).to_be_visible()
                expect(page.locator("#confirmed")).to_be_hidden()
            finally:
                browser.close()
