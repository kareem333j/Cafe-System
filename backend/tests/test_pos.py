import os
import re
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

                page.add_init_script(
                    path=Path(__file__).resolve().parents[2]
                    / "desktop/pos/windows/station-navigation.js"
                )
                page.goto(self.live_server_url + "/pos/")
                expect(page.locator("#username")).to_be_visible()
                page.evaluate("document.fonts.ready")
                self.assertTrue(
                    page.evaluate('document.fonts.check("16px Alexandria", "الفرع")')
                )
                capture("login")
                page.set_viewport_size({"width": 534, "height": 511})

                def check_dialog_fit() -> None:
                    self.assertTrue(
                        page.evaluate(
                            """() => document.documentElement.scrollHeight <= innerHeight
                            && document.documentElement.scrollWidth <= innerWidth"""
                        )
                    )

                check_dialog_fit()
                page.locator("#username").fill("operator")
                page.keyboard.press("Tab")
                page.keyboard.type("wrong")
                page.keyboard.press("Enter")
                expect(page.get_by_role("status")).to_contain_text("بيانات")
                check_dialog_fit()
                page.set_viewport_size({"width": 1440, "height": 900})
                page.locator("#password").fill(password)
                page.keyboard.press("Enter")
                expect(page.locator("#branches button")).to_have_count(2)
                expect(page.locator("body")).not_to_contain_text("Hidden")
                capture("branches")
                page.get_by_role("button", name="الدقي", exact=False).click()
                expect(page.locator("#confirmed")).to_contain_text("الدقي")
                expect(page.locator("html")).to_have_attribute("data-frame", "joined")
                capture("confirmed")
                expect(page.locator("aside .logo")).to_have_count(0)
                page.locator("#show-devices").click()
                page.evaluate("window.cafeNavigation.go(-1)")
                expect(page.locator("#show-orders")).to_have_attribute(
                    "aria-pressed", "true"
                )
                page.evaluate("window.cafeNavigation.go(1)")
                expect(page.locator("#show-devices")).to_have_attribute(
                    "aria-pressed", "true"
                )
                page.locator("#sound-test").click()
                expect(page.locator("#heard")).to_be_visible()
                page.locator("#heard").click()
                expect(page.locator("#sound-state")).to_contain_text("الموظف")
                page.evaluate(
                    "() => { window.AudioContext = class {constructor(){throw new Error('blocked')}} }"
                )
                page.locator("#sound-test").click()
                expect(page.locator("#sound-state")).to_contain_text("السماعة")
                expect(page.locator("#heard")).to_be_hidden()
                page.locator("#preview").click()
                page.evaluate(
                    "() => {window.printCalls=0; window.print = () => {window.printCalls++};}"
                )
                self.assertEqual(page.evaluate("window.printCalls"), 0)
                for width in [58, 80]:
                    page.locator("#paper").select_option(str(width))
                    page.emulate_media(media="print")
                    self.assertTrue(
                        page.evaluate(
                            "Array.from(document.querySelectorAll('#ticket, #ticket *')).every(n=>n.scrollWidth <= n.clientWidth+1 || n.clientWidth === 0)"
                        )
                    )
                    pdf = page.pdf(prefer_css_page_size=True, print_background=True)
                    self.assertTrue(pdf.startswith(b"%PDF"))
                    boxes = re.findall(rb"/MediaBox\s*\[0 0 ([0-9.]+) ([0-9.]+)\]", pdf)
                    self.assertEqual(len(boxes), 1)
                    self.assertAlmostEqual(
                        float(boxes[0][0]) * 25.4 / 72, width, delta=0.5
                    )
                    self.assertAlmostEqual(
                        float(boxes[0][1]) * 25.4 / 72, 110, delta=0.5
                    )
                    if os.getenv("POS_CAPTURE") == "1":
                        (
                            Path(__file__).resolve().parents[2]
                            / "docs/design/pos"
                            / f"sample-{width}.pdf"
                        ).write_bytes(pdf)
                    page.emulate_media(media="screen")
                    page.locator("#print-test").click()
                    expect(page.locator("#print-state")).to_contain_text("تأكد")
                self.assertEqual(page.evaluate("window.printCalls"), 2)
                page.locator("#clear").click()
                expect(page.locator("#paper-state")).to_contain_text("٨٠")
                page.locator("#preview").click()
                page.evaluate(
                    "() => {window.print = () => {throw new Error('unavailable')}}"
                )
                page.locator("#print-test").click()
                expect(page.locator("#print-state")).to_contain_text("راجع")
                expect(page.locator("#clear")).to_be_hidden()
                page.locator("#close-preview").click()
                page.context.set_offline(True)
                expect(page.locator("#devices")).to_be_hidden()
                expect(page.locator("#server")).to_contain_text("غير متاح")
                page.route(
                    "**/api/v1/staff/session/",
                    lambda route: route.fulfill(status=503),
                    times=1,
                )
                with page.expect_response(lambda response: response.status == 503):
                    page.context.set_offline(False)
                expect(page.locator("#devices")).to_be_hidden()
                page.locator("#show-devices").click()
                expect(page.locator("#devices")).to_be_visible()
                expect(page.locator("#sound-state")).to_contain_text("لم")
                expect(page.locator("#paper-state")).to_contain_text("لم")
                self.assertEqual(page.evaluate("window.printCalls"), 2)
                expect(page.locator("#confirmed")).to_contain_text("الدقي")
                page.reload()
                expect(page.locator("#confirmed")).to_contain_text("الدقي")
                expect(page.locator("#devices")).to_be_visible()
                page.locator("#show-orders").click()
                page.locator("#switch").click()
                expect(page.locator("#branches button")).to_have_count(2)
                page.reload()
                expect(page.locator("#branches button")).to_have_count(2)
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
