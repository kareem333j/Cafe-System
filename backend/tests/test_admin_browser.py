import json
import os
import secrets
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connections, transaction
from django.test import LiveServerTestCase, override_settings
from django.utils import timezone
from playwright.sync_api import Route, expect, sync_playwright

from core.src.modules.identity.models import BranchAccess, ManagementGrant
from core.src.modules.platform.models import HybridTransfer
from core.src.modules.reporting.models import SyncCursor
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Tenant

from .test_customer import PHONE
from .test_customer import preview as customer_preview
from .test_photos import sample

DEVICE = secrets.token_hex(32)
HEADERS = {"X-Cafe-Device": DEVICE}


@override_settings(
    MIDDLEWARE=["api.device.require_device", *settings.MIDDLEWARE],
    DESKTOP_KEYS=(DEVICE,),
    CAFE_BACKUP_KEY=secrets.token_urlsafe(48),
    ROOT_URLCONF="api.pos_urls",
    STATIC_URL="/static/",
    **customer_preview(),
)
class ManagementBrowser(LiveServerTestCase):
    def test_hybrid_prompt(self) -> None:
        password = secrets.token_urlsafe()
        user = User.objects.create_user("owner", password=password)
        tenant = Tenant.objects.create(name="Roast", plan="standard")
        grant = ManagementGrant.objects.create(user=user, tenant=tenant, owner=True)
        job = HybridTransfer.objects.create(
            tenant=tenant, grant=grant.pk, trial=uuid4(), seen=timezone.now()
        )
        with sync_playwright() as p:
            edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
            browser = p.chromium.launch(
                executable_path=os.getenv("POS_BROWSER_PATH")
                or (str(edge) if edge.is_file() else None)
            )
            try:
                page = browser.new_page(
                    extra_http_headers=HEADERS, viewport={"width": 390, "height": 710}
                )
                page.goto(self.live_server_url + "/manage/")
                page.locator("[name=username]").fill("owner")
                page.locator("[name=password]").fill(password)
                page.keyboard.press("Enter")
                dialog = page.locator(".hy-box")
                expect(dialog).to_be_visible()
                self.assertTrue(
                    dialog.evaluate(
                        "el=>el.scrollWidth<=el.clientWidth && el.offsetWidth<=innerWidth"
                    )
                )
                dialog.get_by_text("لاحقًا").click()
                expect(dialog).not_to_be_visible()
                page.reload()
                expect(dialog).to_be_visible()
                dialog.get_by_text("مزامنة الآن").click()
                expect(dialog).to_contain_text("تجهيز النسخة")
                dialog.get_by_text("متابعة العمل").click()
                expect(dialog).not_to_be_visible()
            finally:
                browser.close()
        job.refresh_from_db()
        self.assertEqual(job.approved_by, user.pk)
        self.assertEqual(job.phase, "queued")

    def test_setup(self) -> None:
        password = secrets.token_urlsafe()
        user = User.objects.create_user("owner", password=password)

        tenant = Tenant.objects.create(name="Cafe")
        ManagementGrant.objects.create(user=user, tenant=tenant, owner=True)
        with sync_playwright() as p:
            edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
            browser = p.chromium.launch(
                executable_path=os.getenv("POS_BROWSER_PATH")
                or (str(edge) if edge.is_file() else None)
            )
            try:
                page = browser.new_page(
                    extra_http_headers=HEADERS, viewport={"width": 1440, "height": 900}
                )
                page.set_default_timeout(5000)
                visitor = browser.new_page()
                for route_path in (
                    "/manage/",
                    "/pos/",
                    "/api/v1/management/session/",
                    "/api/v1/staff/session/",
                ):
                    result = visitor.request.get(self.live_server_url + route_path)
                    self.assertEqual(result.status, 404)
                visitor.close()
                page.add_init_script(
                    path=Path(__file__).resolve().parents[2]
                    / "desktop/pos/windows/station-navigation.js"
                )
                page.goto(self.live_server_url + "/manage/")
                page.locator("[name=username]").fill("owner")
                expect(page.locator(".signin .mark")).to_have_count(0)
                page.locator("[name=password]").fill(password)
                expect(page.locator("[name=token]")).to_have_count(0)
                page.keyboard.press("Enter")
                page.get_by_role("button", name="تعديل الاسم").click()
                page.locator("[name=tenant]").fill("فنجان ووشّ")
                page.get_by_role("button", name="حفظ اسم المنشأة").click()
                expect(page.locator(".adm-content header")).to_contain_text("فنجان")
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
                page.get_by_text("تحديد سياسة الأسعار").click()
                for field, value in [
                    ("discount", "10"),
                    ("service", "10"),
                    ("tax", "5"),
                ]:
                    page.locator(f"[name={field}]").fill(value)
                tax = page.locator("[name=tax_service]")
                self.assertTrue(
                    tax.evaluate("""el => el.offsetHeight === 19 &&
                    getComputedStyle(el.parentElement).display === "flex" """)
                )
                tax.check()
                page.locator("[name=enabled]").check()

                def drop_response(route: Route) -> None:
                    response = route.fetch()
                    self.assertEqual(response.status, 200)
                    route.abort()

                page.route("**/api/v1/management/*/", drop_response, times=1)
                page.locator(".adm-content header button").click()
                expect(page.locator(".notice")).to_contain_text("غير مؤكد")
                page.locator(".notice button").click()
                expect(page.locator(".good")).to_be_visible()
                page.reload()
                expect(page.locator(".adm-content")).to_have_attribute(
                    "data-page", "branches"
                )
                page.locator('button[data-page="overview"]').click()
                expect(page.locator("main h1")).to_contain_text("نظرة عامة")
                if os.getenv("COUNTER_CAPTURE"):
                    page.locator(".sales-metrics").wait_for()
                    page.screenshot(
                        full_page=True,
                        path=Path(os.environ["COUNTER_CAPTURE"]) / "admin.png",
                    )
                expect(page.locator("html")).to_have_attribute("data-frame", "joined")
                page.locator('button[data-page="receipt"]').click()
                tools = page.locator(".rd-tab-content")
                expect(tools).to_be_visible()
                tab = page.locator(".rd-tabs button").last
                tab.click()
                page.reload()
                expect(tab).to_have_attribute("aria-pressed", "true")
                page.locator(".rd-tabs button").first.click()
                for width in (1440, 960, 720):
                    page.set_viewport_size({"width": width, "height": 670})
                    expect(page.locator("html")).to_have_attribute(
                        "data-frame", "joined" if width >= 1121 else "stacked"
                    )
                    self.assertTrue(
                        page.evaluate(
                            """() => {
                              const root = document.documentElement;
                              return root.scrollHeight <= innerHeight &&
                                root.scrollWidth <= innerWidth &&
                                document.querySelector(".adm-dock").scrollWidth <=
                                  document.querySelector(".adm-dock").clientWidth &&
                                [...document.querySelectorAll(".rd-tabs button")].every(
                                  el => el.scrollWidth <= el.clientWidth
                                ) &&
                                getComputedStyle(root).scrollbarWidth === 'none';
                            }"""
                        )
                    )
                    self.assertTrue(
                        tools.evaluate(
                            """el => {
                              el.scrollTop = 150;
                              return el.scrollTop > 0 && window.scrollY === 0;
                            }"""
                        )
                    )
                page.set_viewport_size({"width": 1440, "height": 900})
                page.locator('.adm-dock button[data-page="partners"]').click()
                choices = page.locator("#finance-pages")
                with page.expect_response(
                    lambda r: "/partners/" in r.url and not r.url.endswith("/summary/")
                ) as ledger:
                    choices.get_by_text("المشتريات والتلفيات").click()
                expense_branch = UUID(ledger.value.url.split("/")[-3])
                self.assertNotIn("syncEnabled", ledger.value.json())

                def provision_sync() -> None:
                    try:
                        with transaction.atomic():
                            bind_branch(tenant.pk, expense_branch)
                            SyncCursor.objects.create(
                                tenant=tenant,
                                branch_id=expense_branch,
                                trial=uuid4(),
                                status="retry",
                                due=timezone.now(),
                            )
                    finally:
                        connections.close_all()

                with ThreadPoolExecutor(max_workers=1) as pool:
                    pool.submit(provision_sync).result()
                page.locator(".fn-bar").get_by_role(
                    "button", name="تحديث", exact=True
                ).click()
                sync = page.locator(".fn-sync")
                expect(sync).to_contain_text("تعذر الاتصال")
                sync.get_by_role("button", name="مزامنة الآن").click()
                expect(sync).to_contain_text("في الانتظار")
                expect(page.locator(".fn h2")).to_have_text("المشتريات والتلفيات")
                page.locator('button[data-page="overview"]').click()
                expect(page.locator("main h1")).to_contain_text("نظرة عامة")
                page.evaluate("window.cafeNavigation.go(-1)")
                expect(page.locator(".fn h2")).to_have_text("المشتريات والتلفيات")
                expect(choices).not_to_be_visible()
                page.evaluate("window.cafeNavigation.go(1)")
                expect(page.locator("main h1")).to_contain_text("نظرة عامة")
                page.get_by_role("button", name="فريق العمل").click()
                expect(page.locator(".team-grid")).to_be_visible()
                expect(page.locator(".adm-brand")).to_have_count(0)
                page.evaluate("window.cafeNavigation.go(-1)")
                expect(page.locator("main h1")).to_contain_text("نظرة عامة")
                page.evaluate("window.cafeNavigation.go(1)")
                expect(page.locator(".team-grid")).to_be_visible()
                with page.expect_download() as event:
                    page.evaluate("window.cafeNavigation.backup('failed')")
                exported = json.loads(event.value.path().read_text(encoding="utf8"))
                self.assertEqual(exported["branches"][0]["name"], "الدقي")
                self.assertTrue(exported["branches"][0]["order_policy"]["enabled"])
                self.assertNotIn("id", exported["branches"][0])
                page.evaluate("window.cafeNavigation.openBackup()")
                vault = page.locator("#backups")
                expect(vault).to_be_visible()
                with page.expect_download() as copy:
                    vault.locator("button.primary").click()
                archive = copy.value.path()
                self.assertTrue(archive.read_bytes().startswith(b"CCBK"))
                vault.locator("input").set_input_files(archive)
                expect(vault.locator("dd")).to_have_count(4)
                expect(vault.locator("dd").nth(1)).to_have_text("0")
                vault.locator("form button").click()
                page.get_by_role("button", name="كاشير", exact=True).click()
                expect(page.get_by_label("التحصيل وإدارة الشيفت")).to_be_checked()
                employee = page.locator(".team-grid form")
                employee.locator("[name=username]").fill("service.test")
                employee.locator("[name=password]").fill(secrets.token_urlsafe())
                employee.locator(".primary").click()
                page.get_by_role("button", name="تعديل", exact=True).click()
                employee.locator("[name=username]").fill("service.updated")
                employee.locator("[name=password]").fill(secrets.token_urlsafe())
                employee.locator(".primary").click()
                expect(page.locator(".team-grid section strong")).to_have_text(
                    "service.updated"
                )
                page.get_by_role("button", name="تعديل", exact=True).click()
                if os.getenv("COUNTER_CAPTURE"):
                    page.screenshot(
                        full_page=True,
                        path=Path(os.environ["COUNTER_CAPTURE"]) / "team.png",
                    )
                page.once("dialog", lambda d: d.accept())
                page.get_by_role("button", name="حذف من الفرع").click()
                expect(page.locator(".team-grid section strong")).to_have_count(0)
                page.get_by_role("button", name="المحذوفون").click()
                page.get_by_role("button", name="استعادة كحساب موقوف").click()
                expect(page.locator(".team-grid section strong")).to_have_count(0)
                page.get_by_role("button", name="إلغاء", exact=True).click()
                page.locator(".adm-topbar").get_by_role(
                    "button", name="إعداد الفرع", exact=True
                ).click()
                expect(page.locator(".adm-branch-select option:checked")).to_have_count(
                    1
                )
                expect(
                    page.locator(".adm-branch-select option").filter(has_text="الدقي")
                ).to_have_count(1)
                expect(page.locator("[name=name]")).to_have_value("الدقي")
                expect(page.locator("[name=closes]")).to_have_value("02:00")
                expect(page.locator(".chip")).to_contain_text("2027-01-01")
                page.get_by_role("button", name="نظرة عامة").click()
                panel = page.locator(".public-link")
                panel.locator("summary").click()
                panel.locator("[name=site]").fill("cafe-one")
                panel.locator("[name=branch]").fill("dokki")
                panel.locator("[name=enabled]").check()
                panel.get_by_role("button", name="حفظ الرابط").click()
                public_url = panel.get_by_label("رابط الفرع").input_value()
                self.assertEqual(
                    public_url,
                    self.live_server_url + "/api/v1/cafe-one/menu?branch=dokki",
                )
                expect(page.locator("main")).to_contain_text("الدقي")
                page.locator(".adm-topbar").get_by_role(
                    "button", name="إعداد الفرع", exact=True
                ).click()
                expect(page.locator("[name=name]")).to_have_value("الدقي")
                page.evaluate("document.fonts.ready")
                if os.getenv("ADMIN_CAPTURE") == "1":
                    output = Path(__file__).resolve().parents[2] / "docs/design/admin"
                    output.mkdir(exist_ok=True)
                    page.screenshot(path=output / "setup.png", full_page=True)
                with page.expect_response(
                    lambda r: "/floor/" in r.url and r.request.method == "GET"
                ) as floor_response:
                    page.get_by_role("button", name="الصالات والطاولات").click()
                branch_id = UUID(floor_response.value.url.split("/")[-2])

                def provision_cashier() -> None:
                    try:
                        cashier = User.objects.create_user("cashier", password=password)
                        BranchAccess.objects.create(
                            user=cashier,
                            tenant=tenant,
                            branch_id=branch_id,
                            can_read=True,
                            can_receive_orders=True,
                            can_collect=True,
                            can_create_orders=True,
                            can_search_history=True,
                            can_prepare_bar=True,
                            can_handoff=True,
                        )
                    finally:
                        connections.close_all()

                with ThreadPoolExecutor(max_workers=1) as workers:
                    workers.submit(provision_cashier).result()
                page.locator("[name=areaName]").fill("التراس")
                page.get_by_role("button", name="إضافة صالة").click()
                expect(page.locator("[name=area] option")).to_have_count(1)
                page.locator("[name=start]").fill("11")
                page.locator("[name=count]").fill("2")
                page.get_by_role("button", name="إضافة طاولات").click()
                expect(page.locator(".paper img")).to_have_count(2)
                for img in page.locator(".paper img").all():
                    img.evaluate("i=>i.decode()")
                customer = browser.new_page(viewport={"width": 390, "height": 844})
                customer.set_default_timeout(6000)
                fixed = page.locator(".paper a").first.get_attribute("href")
                assert fixed
                customer.goto(fixed)
                expect(customer.locator("main div")).to_contain_text("11")
                expect(customer.locator(".account button")).to_have_count(2)
                expect(customer.locator("main > button")).to_have_count(0)
                customer.get_by_text("أول مرة", exact=False).click()
                customer.reload()
                expect(customer.locator("[name=password]")).to_have_value("")
                customer.locator("[name=phone]").fill(PHONE)
                customer.locator("[name=password]").fill(password)
                customer.locator("[name=name]").fill("سارة")
                customer.get_by_text("إنشاء الحساب", exact=True).click()
                expect(customer.locator("[name=code]")).to_have_count(0)
                expect(customer.locator(".account h1")).to_contain_text("لسه مش متاح")
                self.assertNotIn("#", customer.url)
                if os.getenv("FLOOR_CAPTURE") == "1":
                    folder = Path(__file__).resolve().parents[2] / "docs/design/admin"
                    page.screenshot(path=folder / "floor.png", full_page=True)
                    customer.screenshot(path=folder / "fixed.png")

                page.once("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button", name="كود واحد للفرع").click()
                expect(page.locator(".paper a")).to_have_count(1)
                customer.reload()
                expect(customer.locator("h1")).to_contain_text("مش ساري")
                shared = page.locator(".paper a").get_attribute("href")
                assert shared
                customer.goto(shared)
                expect(customer.locator("h1")).to_contain_text("اختار ترابيزتك")
                if os.getenv("FLOOR_CAPTURE") == "1":
                    customer.screenshot(path=folder / "shared.png")
                customer.get_by_role("button", name="ترابيزة 12 · التراس").click()
                customer.reload()
                customer.get_by_role("button", name="تأكيد الترابيزة").click()
                expect(customer.locator(".account h1")).to_contain_text("لسه مش متاح")
                customer.get_by_text("تسجيل الخروج").click()
                customer.get_by_text("عندك حساب", exact=False).click()
                customer.locator("[name=phone]").fill(PHONE)
                customer.locator("[name=password]").fill(password)
                customer.get_by_text("دخول المنيو").click()
                expect(customer.locator(".account h1")).to_contain_text("لسه مش متاح")
                customer.reload()
                expect(customer.locator("main div")).to_contain_text("12")
                self.assertTrue(
                    customer.evaluate(
                        "document.documentElement.scrollWidth<=innerWidth"
                    )
                )
                page.locator(".adm-topbar").get_by_role(
                    "button", name="إعداد الفرع"
                ).click()
                page.locator(".adm-branch-select").select_option("__new__")
                for field, value in [
                    ("name", "المعادي"),
                    ("address", "شارع النيل"),
                    ("opens", "08:00"),
                    ("closes", "02:00"),
                    ("day_start", "04:00"),
                ]:
                    page.locator(f"[name={field}]").fill(value)
                page.locator(".adm-content header button").click()
                expect(
                    page.locator(".adm-branch-select option:checked")
                ).to_contain_text("المعادي")
                page.reload()
                expect(
                    page.locator(".adm-branch-select option:checked")
                ).to_contain_text("المعادي")
                page.locator(".adm-branch-select").select_option(label="الدقي")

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
                click("تفعيل اختيارات السكر")
                click("إضافة بديل حليب")
                for key, value in [
                    ("milkName", "حليب شوفان"),
                    ("milkPrice", "15"),
                ]:
                    page.locator(f"[name={key}]").fill(value)
                click("＋ إضافة اختيار")
                for field, value in [
                    ("size", "كبير"),
                    ("sizePrice", "75"),
                    ("extra", "شوت"),
                    ("extraPrice", "10"),
                ]:
                    page.locator(f"[name={field}]").fill(value)
                for flavour, delta in [("فانيليا", "5"), ("بندق", "8")]:
                    click("＋ إضافة اختيار")
                    page.locator("[name=extra]").last.fill(flavour)
                    page.locator("[name=extraPrice]").last.fill(delta)
                click("إضافة مجموعة")
                page.locator("[name=groupName]").fill("النكهات")
                for key, value in [("minimum", "1"), ("maximum", "2"), ("free", "1")]:
                    page.locator(f"[name={key}]").fill(value)
                page.locator("[name=groupMember]").nth(2).check()
                page.locator("[name=groupMember]").nth(1).check()
                click("إضافة تعارض")
                page.locator("[name=conflictLeft]").select_option(label="شوت")
                page.locator("[name=conflictRight]").select_option(label="سكر اتنين")
                click("حفظ")
                expect(page.locator("article")).to_contain_text("75.00")
                click("معاينة العميل")
                click("معاينة الاختيارات")
                expect(page.get_by_role("dialog")).to_contain_text("كبير")
                expect(page.get_by_role("dialog")).to_contain_text("شوت")
                expect(page.get_by_role("dialog")).to_contain_text("اختار السكر")
                page.get_by_role("dialog").get_by_text("سكر واحدة", exact=True).click()
                expect(page.get_by_role("dialog")).to_contain_text(
                    "كمّل اختيارات النكهات"
                )
                page.get_by_role("dialog").get_by_label("فانيليا").select_option("1")
                page.get_by_role("dialog").get_by_role("checkbox").check()
                expect(page.get_by_role("dialog")).to_contain_text("85.00")
                preview = page.get_by_role("dialog")
                preview.get_by_text("سكر اتنين", exact=True).click()
                expect(preview).to_contain_text("مينفعش تجمع بين")
                preview.get_by_text("سكر واحدة", exact=True).click()
                preview.get_by_text("حليب شوفان").click()
                expect(preview).to_contain_text("100.00")
                page.keyboard.press("Escape")
                click("إدارة المنيو")
                click("مراجعة ونشر")
                page.locator(".approval input").check()
                click("نشر المسودة")
                expect(page.locator(".adm-content header")).to_contain_text(
                    "الإصدار النشط 1"
                )
                click("العودة للمسودة")
                guest = browser.new_page(viewport={"width": 360, "height": 790})
                guest.route("**/api/v1/cafe-one/", lambda route: route.abort())
                guest.goto(public_url)
                expect(guest.locator("article").first).to_contain_text("75.00")
                for width in (360, 1280):
                    guest.set_viewport_size({"width": width, "height": 800})
                    self.assertTrue(
                        guest.evaluate(
                            "document.documentElement.scrollWidth <= innerWidth"
                        )
                    )
                    product_image = guest.locator("article img").first
                    product_image.evaluate("img=>img.decode()")
                    self.assertEqual(
                        product_image.evaluate("img=>getComputedStyle(img).objectFit"),
                        "contain",
                    )
                category = guest.locator("nav button").last
                category.click()
                guest.reload()
                expect(category).to_have_attribute("aria-pressed", "true")
                guest.get_by_role("searchbox").fill("xyz-none")
                expect(guest.locator("article").first).to_be_hidden()
                guest.close()
                customer.reload()
                expect(customer.locator("main")).to_contain_text("75.00")
                expect(customer.locator("article")).to_contain_text("75.00")
                self.assertEqual(
                    customer.locator(".products").evaluate(
                        "el=>getComputedStyle(el).gridTemplateColumns.split(' ').length"
                    ),
                    2,
                )
                if os.getenv("COUNTER_CAPTURE"):
                    customer.set_viewport_size({"width": 1366, "height": 850})
                    customer.screenshot(
                        path=Path(os.environ["COUNTER_CAPTURE"]) / "customer.png"
                    )
                    customer.set_viewport_size({"width": 390, "height": 844})
                filters = customer.get_by_role("button", name="تصفية", exact=True)
                filters.click()
                customer.locator(".options input[type=checkbox]").first.check()
                filters.click()
                customer.get_by_role("button", name="مسح التصفية", exact=True).click()
                expect(customer.locator(".products article")).to_have_count(1)
                customer.get_by_role("button", name="طلباتي", exact=True).click()
                expect(customer.get_by_role("dialog")).to_contain_text(
                    "لسه ما طلبتش من الفرع ده"
                )
                customer.get_by_role("button", name="فتح السلة").click()
                expect(customer.get_by_role("dialog")).to_contain_text("السلة فاضية")
                customer.keyboard.press("Escape")
                customer.get_by_role("button", name="اطلبه دلوقتي").click()
                expect(customer.get_by_role("dialog")).to_contain_text("75.00")
                customer.keyboard.press("Escape")
                customer.get_by_role("button", name="حسابي", exact=True).click()
                expect(customer.get_by_role("dialog")).to_contain_text("12")
                customer.keyboard.press("Escape")
                customer.locator("article img").first.evaluate("i=>i.decode()")
                self.assertEqual(
                    customer.locator("article img").first.evaluate(
                        "i=>getComputedStyle(i).objectFit"
                    ),
                    "contain",
                )

                def tap(label: str) -> None:
                    customer.get_by_role("button", name=label, exact=True).click()

                dialog = customer.get_by_role("dialog")
                selected = customer.locator(".categories button").last
                selected.click()
                for attempt in range(2):
                    tap("اختار التفاصيل")
                    if not attempt:
                        customer.reload()
                        expect(selected).to_have_attribute("aria-pressed", "true")
                        expect(dialog).to_be_visible()
                    expect(
                        dialog.get_by_role("button", name="أضف للسلة")
                    ).to_be_disabled()
                    dialog.get_by_text("من غير سكر", exact=True).click()
                    dialog.get_by_text("سكر واحدة", exact=True).click()
                    expect(dialog.locator('input[name="sugar"]:checked')).to_have_count(
                        1
                    )
                    expect(dialog).to_contain_text("كمّل اختيارات النكهات")
                    tap("+ فانيليا")
                    expect(dialog).to_contain_text("متبقي مجانًا 0")
                    tap("+ بندق")
                    expect(dialog.locator("strong")).to_contain_text("80.00")
                    expect(dialog.get_by_role("button", name="+ بندق")).to_be_disabled()
                    tap("− بندق")
                    dialog.get_by_role("button", name="+ شوت").click()
                    expect(dialog.locator("strong")).to_contain_text("85.00")
                    dialog.get_by_text("سكر اتنين", exact=True).click()
                    expect(dialog).to_contain_text("مينفعش تجمع بين")
                    expect(
                        dialog.get_by_role("button", name="أضف للسلة")
                    ).to_be_disabled()
                    tap("راجع المطلوب")
                    dialog.get_by_text("سكر واحدة", exact=True).click()
                    dialog.get_by_text("حليب شوفان").click()
                    expect(dialog.locator("strong")).to_contain_text("100.00")
                    dialog.get_by_text("الحليب الأصلي").click()
                    expect(dialog.locator("strong")).to_contain_text("85.00")
                    tap("أضف للسلة")
                customer.route(
                    "**/customer/quote/", lambda route: route.abort(), times=1
                )
                tap("السلة · 2")
                expect(dialog).to_contain_text("الاتصال اتقطع")
                tap("مراجعة الأسعار")
                expect(dialog).to_contain_text("مجموع الأصناف · 170.00")
                expect(dialog.locator(".line")).to_have_count(1)
                expect(dialog).to_contain_text("170.00")
                tap("نسخة بتخصيص مختلف")
                expect(dialog.locator("strong")).to_contain_text("85.00")
                expect(dialog.get_by_role("textbox")).to_have_value("")
                dialog.get_by_role("textbox").fill("س" * 251)
                expect(dialog.get_by_role("button", name="أضف للسلة")).to_be_disabled()
                dialog.get_by_role("textbox").fill("س" * 250)
                expect(dialog.get_by_role("button", name="أضف للسلة")).to_be_enabled()
                tap("رجوع")
                expect(dialog.locator(".line")).to_have_count(1)
                expect(dialog).to_contain_text("170.00")
                tap("نسخة بتخصيص مختلف")
                dialog.get_by_role("textbox").fill("تلج قليل")
                tap("أضف للسلة")
                expect(dialog.locator(".line")).to_have_count(2)
                expect(dialog).to_contain_text("255.00")
                expect(dialog.locator(".line").first).not_to_contain_text("تلج قليل")
                expect(dialog.locator(".line").last).to_contain_text("تلج قليل")
                dialog.locator(".line").last.get_by_text("حذف", exact=True).click()
                expect(dialog).to_contain_text("170.00")
                tap("تعديل نسخة واحدة")
                dialog.get_by_role("button", name="− شوت").click()
                tap("حفظ التعديل")
                expect(dialog.locator(".line")).to_have_count(2)
                expect(dialog).to_contain_text("160.00")
                dialog.get_by_text("حذف", exact=True).first.click()
                expect(dialog.locator(".line")).to_have_count(1)
                tap("تراجع عن الحذف")
                expect(dialog).to_contain_text("160.00")
                for width in [320, 360, 430, 768]:
                    customer.set_viewport_size({"width": width, "height": 800})
                    self.assertTrue(dialog.evaluate("d=>d.scrollWidth<=d.clientWidth"))
                dialog.get_by_text("حذف", exact=True).last.click()
                tap("كمّل اختيارك")
                customer.get_by_role("searchbox").fill("غير موجود")
                expect(customer.locator("article")).to_have_count(0)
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
                click("تعديل")
                page.locator("[name=sizePrice]").fill("80")
                click("حفظ")
                click("مراجعة ونشر")
                click("تغييرات السعر")
                impact = page.locator(".release-impact table")
                expect(impact).to_contain_text("75.00")
                expect(impact).to_contain_text("80.00")
                expect(impact).not_to_contain_text("88.00")
                click("التوفر")
                expect(impact).to_contain_text("متاح")
                click("معاينة الموبايل")
                expect(page.locator(".release-phone")).to_contain_text("80.00")
                expect(page.locator(".release-phone")).not_to_contain_text("75.00")
                page.locator(".approval input").check()
                click("نشر المسودة")
                expect(page.locator(".adm-content header")).to_contain_text(
                    "الإصدار النشط 2"
                )
                click("العودة للمسودة")
                tap("السلة · 1")
                tap("تحديث السلة")
                expect(dialog).to_contain_text("السعر الجديد 90.00")
                tap("تعديل")
                dialog.get_by_role("textbox").fill("تلج خفيف")
                tap("وافق على السعر الجديد")
                expect(dialog).to_contain_text("مجموع الأصناف · 90.00")
                expect(dialog.locator(".bill")).to_contain_text("93.56")
                tap("تعديل")
                dialog.get_by_text("حليب شوفان").click()
                tap("حفظ التعديل")
                expect(dialog).to_contain_text("مجموع الأصناف · 105.00")
                expect(dialog.locator(".bill")).to_contain_text("109.15")
                click("تعديل")
                page.locator("[name=extra]").nth(1).locator("xpath=../..").get_by_role(
                    "checkbox"
                ).uncheck()
                click("حفظ")
                click("مراجعة ونشر")
                page.locator(".approval input").check()
                click("نشر المسودة")
                expect(page.locator(".adm-content header")).to_contain_text(
                    "الإصدار النشط 3"
                )
                click("العودة للمسودة")
                tap("تأكيد وإرسال الطلب")
                tap("مراجعة السلة")
                tap("تحديث السلة")
                expect(dialog).to_contain_text("مش متاح دلوقتي · فانيليا")
                expect(
                    dialog.get_by_role("button", name="تأكيد وإرسال الطلب")
                ).to_have_count(0)
                tap("راجع الاختيارات")
                expect(dialog.get_by_role("textbox")).to_have_value("تلج خفيف")
                expect(dialog).to_contain_text("كمّل اختيارات النكهات")
                tap("+ بندق")
                tap("رجوع")
                expect(dialog).to_contain_text("مش متاح دلوقتي · فانيليا")
                tap("راجع الاختيارات")
                tap("+ بندق")
                tap("اعتمد التعديلات")
                expect(dialog.locator(".bill")).to_contain_text("109.15")
                customer.route("**/customer/orders/", drop_response, times=1)
                with patch("api.order_service.serving", return_value=True):
                    tap("تأكيد وإرسال الطلب")
                    tap("إعادة المحاولة بنفس الطلب")
                    expect(customer.locator("h1")).to_contain_text("مستني قبول")
                customer.reload()
                expect(customer.locator("h1")).to_contain_text("مستني قبول")
                expect(customer.locator("li[aria-current=step]")).to_contain_text(
                    "وصلنا طلبك"
                )
                customer.locator(".order-progress summary").click()
                expect(customer.locator(".tracked-line")).to_contain_text("بندق")
                expect(customer.locator(".tracked-line img")).to_have_count(1)
                tap("ارجع للمنيو")
                expect(dialog).to_contain_text("آيس لاتيه")
                expect(dialog.get_by_role("button", name="أضف للسلة")).to_have_count(0)
                tap("متابعة الطلب")
                customer.route(
                    "**/customer/orders/", lambda route: route.abort(), times=1
                )
                tap("تحديث حالة الطلب")
                expect(customer.locator("[role=status]")).to_contain_text(
                    "آخر حالة محفوظة"
                )
                expect(customer.locator("h1")).to_contain_text("مستني قبول")
                terminal = browser.new_page(extra_http_headers=HEADERS)
                terminal.goto(self.live_server_url + "/manage/")
                terminal.locator("[name=username]").fill("cashier")
                terminal.locator("[name=password]").fill(password)
                terminal.keyboard.press("Enter")
                expect(terminal.locator("#branches")).to_be_hidden()
                expect(terminal.locator("#orders article")).to_have_count(1)
                expect(terminal.locator("#orders article")).to_contain_text("109.15")
                terminal.locator("#orders input").fill("xyz")
                expect(terminal.locator("#orders article")).to_have_count(0)
                terminal.locator("#orders input").clear()
                terminal.locator(".products article").first.wait_for()
                terminal.get_by_role("button", name="وضع العرض", exact=True).click()
                trial = terminal.locator("dialog.showroom")
                expect(trial.locator(".product-card")).to_have_count(32)
                trial.locator(".product-pick").first.click()
                expect(trial.locator(".cart-line-card")).to_have_count(1)
                trial.locator(".showroom-bar button").click()
                expect(trial).to_have_count(0)
                expect(terminal.locator(".cart-line-card")).to_have_count(0)
                terminal.keyboard.press("F2")
                expect(terminal.locator(".finder input")).to_be_focused()
                for width, height in [(960, 620), (1280, 720), (1920, 1080)]:
                    terminal.set_viewport_size({"width": width, "height": height})
                    self.assertTrue(
                        terminal.evaluate(
                            """()=>['aside','.basket','.picker','.live-board'].every(s=>{const r=document.querySelector(s).getBoundingClientRect();return r.left>=0&&r.right<=innerWidth+1&&r.bottom<=innerHeight+1&&r.height>0})"""
                        ),
                        width,
                    )
                terminal.set_viewport_size({"width": 1280, "height": 720})
                if os.getenv("COUNTER_CAPTURE"):
                    terminal.wait_for_timeout(300)
                    terminal.wait_for_timeout(300)
                    terminal.screenshot(
                        full_page=True,
                        path=Path(os.environ["COUNTER_CAPTURE"]) / "counter.png",
                    )
                terminal.get_by_text("قبول الطلب", exact=True).click()
                expect(terminal.locator("#orders article")).to_have_count(0)
                tap("تحديث حالة الطلب")
                expect(customer.locator("h1")).to_contain_text("قِبل طلبك")
                terminal.get_by_text("تحديث التذاكر", exact=True).filter(
                    visible=True
                ).click()
                expect(terminal.locator("#working article")).to_have_count(1)
                expect(terminal.locator("#serving article")).to_have_count(0)
                terminal.locator("#show-prep").click()
                terminal.reload()
                expect(terminal.locator("body")).to_have_attribute("data-view", "prep")
                prep = terminal.locator("#preparation")
                prep.get_by_text("تحديث التذاكر").click()
                expect(prep.locator("article")).to_have_count(1)
                expect(prep).not_to_contain_text("109.15")
                expect(prep).to_contain_text("شوت")
                expect(prep).to_contain_text("بندق")
                expect(prep).not_to_contain_text("فانيليا")
                expect(prep).to_contain_text("بديل الحليب · حليب شوفان")
                expect(prep).to_contain_text("سكر واحدة")
                expect(prep).not_to_contain_text("من غير سكر")
                expect(prep).to_contain_text("تلج خفيف")
                picture = prep.locator("img")
                picture.scroll_into_view_if_needed()
                picture.evaluate("i=>i.decode()")
                self.assertEqual(
                    picture.evaluate("i=>getComputedStyle(i).objectFit"), "contain"
                )

                def lose_start(route: Route) -> None:
                    if route.request.method == "POST":
                        drop_response(route)
                    else:
                        route.continue_()

                terminal.route("**/preparation/bar/", lose_start)
                prep.get_by_text("بدء التحضير", exact=True).click()
                expect(prep).to_contain_text("تعذّر تحديث المحطة")
                terminal.unroute("**/preparation/bar/", lose_start)
                prep.get_by_text("تحديث التذاكر").click()
                expect(prep).to_contain_text("إنهاء التحضير")
                tap("تحديث حالة الطلب")
                expect(customer.locator("h1")).to_contain_text("بيتحضّر")
                prep.get_by_text("إنهاء التحضير", exact=True).click()
                expect(prep.locator("article")).to_have_count(0)
                tap("تحديث حالة الطلب")
                expect(customer.locator("h1")).to_contain_text("جاهز للتسليم")
                terminal.locator("#show-orders").click()
                expect(terminal.locator("#serving article")).to_have_count(1)
                expect(terminal.locator("#working article")).to_have_count(0)
                terminal.locator("#show-prep").click()
                prep.get_by_text("التجميع والتسليم", exact=True).click()
                prep.get_by_text("تأكيد التسليم", exact=True).click()
                expect(prep.locator("article")).to_have_count(0)
                tap("تحديث حالة الطلب")
                expect(customer.locator("h1")).to_contain_text("تم تسليم")
                expect(customer.locator("li[aria-current=step]")).to_contain_text(
                    "وصل لترابيزتك"
                )
                tap("خدمات الترابيزة والتقييم")
                tap("طلب مياه")
                expect(dialog).to_contain_text("في انتظار الفريق")
                tap("5 من 5")
                dialog.locator("input").fill("خدمة سريعة")
                tap("إرسال التقييم")
                expect(dialog).to_contain_text("شكرًا لتقييمك")
                customer.keyboard.press("Escape")
                customer.goto(shared)
                expect(
                    customer.get_by_role("button", name="ترابيزة 12 · التراس")
                ).to_have_count(0)
                terminal.locator("#show-orders").click()
                terminal.set_default_timeout(6500)

                def desk(label: str) -> None:
                    terminal.get_by_role("button", name=label, exact=True).click()

                desk("فتح الشيفت")
                desk("تم توصيل المياه")
                desk("تسجيل الدفع")
                expect(terminal.get_by_role("dialog")).to_contain_text("109.15")
                if os.getenv("COUNTER_CAPTURE"):
                    terminal.wait_for_timeout(300)
                    terminal.screenshot(
                        path=Path(os.environ["COUNTER_CAPTURE"]) / "payment.png",
                    )
                desk("تأكيد استلام النقدية")
                expect(terminal.locator(".metrics")).to_contain_text("109.15")
                desk("طلبات اليوم المنتهية")
                desk("طباعة الفاتورة")
                expect(terminal.locator(".thermal-sheet")).to_contain_text("109.15")
                if os.getenv("COUNTER_CAPTURE"):
                    terminal.wait_for_timeout(300)
                    terminal.screenshot(
                        path=Path(os.environ["COUNTER_CAPTURE"]) / "receipt.png",
                    )
                terminal.emulate_media(media="print")
                expect(terminal.locator(".thermal-sheet")).to_be_visible()
                terminal.emulate_media(media="screen")
                terminal.keyboard.press("Escape")
                terminal.locator("#show-prep").click()
                desk("الفواتير")
                terminal.get_by_role("dialog").get_by_role(
                    "button", name="طباعة الفاتورة"
                ).click()
                expect(terminal.locator(".thermal-sheet")).to_contain_text("109.15")
                terminal.keyboard.press("Escape")
                terminal.locator("#show-orders").click()
                desk("متابعة الطلبات")
                # This branch has a fixed holiday. Exercise checkout independently of wall time.
                self.enterContext(patch("api.counter.serving", return_value=True))
                desk("＋ طلب جديد")
                terminal.get_by_placeholder("اسم العميل").fill("سارة")
                terminal.get_by_placeholder("رقم الموبايل").fill(PHONE)
                terminal.locator(".products article button:first-child").first.click()
                terminal.get_by_label("سكر واحدة", exact=True).check()
                terminal.get_by_label("بندق", exact=True).check()
                desk("إضافة")
                desk("زيادة الكمية")
                expect(terminal.locator(".cart-head b")).to_have_text("2")
                desk("تقليل الكمية")
                desk("تخصيص")
                expect(terminal.get_by_label("بندق", exact=True)).to_be_checked()
                desk("حفظ التعديل")
                expect(terminal.locator(".cart-total .amounts")).to_be_visible()
                terminal.locator(".finder input").fill("xyz")
                expect(terminal.locator(".products article")).to_have_count(0)
                terminal.locator(".finder input").clear()
                terminal.locator("#show-prep").click()
                terminal.locator("#show-orders").click()
                expect(terminal.locator(".cart-head b")).to_have_text("1")
                expect(
                    terminal.get_by_role("button", name="حذف", exact=True)
                ).to_be_visible()
                if os.getenv("COUNTER_CAPTURE"):
                    terminal.screenshot(
                        path=Path(os.environ["COUNTER_CAPTURE"]) / "manual.png",
                        mask=[terminal.get_by_placeholder("رقم الموبايل")],
                    )
                terminal.keyboard.press("F8")
                desk("تأكيد الطلب")
                desk("تحضير الطلب بالكامل")
                desk("تجهيز الطلب بالكامل")
                expect(terminal.locator("#serving")).to_contain_text("سارة")
                terminal.keyboard.press("F4")
                terminal.get_by_role("dialog").get_by_role("textbox").fill("سارة")
                terminal.get_by_role("dialog").get_by_role(
                    "button", name="بحث العملاء"
                ).click()
                expect(terminal.get_by_role("dialog").locator("article")).to_have_count(
                    2
                )
                terminal.keyboard.press("Escape")
                desk("إنهاء الشيفت")
                terminal.get_by_placeholder("كلمة مرور الموظف").fill(password)
                terminal.get_by_role("dialog").get_by_role(
                    "button", name="إنهاء الشيفت"
                ).click()
                expect(
                    terminal.get_by_role("button", name="فتح الشيفت")
                ).to_be_visible()
                for width in (360, 768, 1366):
                    terminal.set_viewport_size({"width": width, "height": 900})
                    self.assertTrue(
                        terminal.evaluate(
                            "document.documentElement.scrollWidth<=innerWidth"
                        ),
                        width,
                    )
                terminal.set_viewport_size({"width": 360, "height": 800})
                terminal.locator(".register-jump button").nth(1).click()
                expect(terminal.locator(".cart-head")).to_be_in_viewport()
                terminal.close()
                sales = browser.new_page(
                    extra_http_headers=HEADERS,
                    storage_state=page.context.storage_state(),
                )
                sales.set_viewport_size({"width": 1440, "height": 1100})
                sales.goto(self.live_server_url + "/manage/")
                expect(sales.locator(".feedback")).to_contain_text("خدمة سريعة")
                sales.locator(".month-report summary").click()
                expect(sales.locator(".month-report")).to_contain_text("109.15")
                with sales.expect_download() as export:
                    sales.get_by_role("button", name="تصدير أيام الشهر").click()
                self.assertIn("109.15", export.value.path().read_text(encoding="utf-8"))
                if os.getenv("COUNTER_CAPTURE"):
                    sales.screenshot(
                        full_page=True,
                        path=Path(os.environ["COUNTER_CAPTURE"]) / "sales.png",
                    )
                for width in (360, 768, 1366):
                    sales.set_viewport_size({"width": width, "height": 900})
                    self.assertTrue(
                        sales.evaluate(
                            "document.documentElement.scrollWidth<=innerWidth"
                        ),
                        width,
                    )
                sales.close()
                tap("ترابيزة 11 · التراس")
                tap("تأكيد الترابيزة")
                expect(customer.get_by_role("searchbox")).to_be_visible()
                tap("المنيو")
                tap("الرئيسية")
                customer.route(
                    "**/customer/history/", lambda route: route.abort(), times=1
                )
                tap("طلباتي")
                expect(dialog).to_contain_text("تعذّر تحميل الطلبات")
                tap("تحديث الطلبات")
                expect(dialog).to_contain_text("تم تسليم طلبك")
                expect(dialog).to_contain_text("109.15")
                expect(dialog).not_to_contain_text("تلج خفيف")
                tap("كرّر آخر طلب")
                expect(dialog).to_contain_text("السعر الجديد 105.00")
                tap("أضف الطلب للسلة")
                expect(dialog.locator(".bill")).to_contain_text("109.15")
                expect(dialog).not_to_contain_text("تلج خفيف")
                tap("حذف")
                tap("كمّل اختيارك")
                tap("طلباتي")
                tap("راجع وكرّر الصنف")
                expect(dialog.get_by_role("textbox")).to_have_value("")
                expect(dialog.locator("strong")).to_contain_text("105.00")
                tap("رجوع")
                expect(dialog).to_contain_text("تم تسليم طلبك")
                tap("راجع وكرّر الصنف")
                tap("أضف للسلة")
                expect(dialog.locator(".bill")).to_contain_text("109.15")
                tap("حذف")
                tap("كمّل اختيارك")
                tap("اختار التفاصيل")
                dialog.get_by_text("سكر واحدة", exact=True).click()
                tap("+ بندق")
                dialog.get_by_role("textbox").fill("تلج خفيف")
                tap("احفظ في المفضلة")
                expect(dialog).to_contain_text("اتحفظت اختياراتك")
                tap("رجوع")
                tap("المفضلة")
                expect(dialog).to_contain_text("بندق")
                expect(dialog).not_to_contain_text("تلج خفيف")
                tap("تعديل")
                expect(dialog.get_by_role("textbox")).to_have_value("")
                dialog.get_by_text("من غير سكر", exact=True).click()
                customer.route("**/customer/favorites/", drop_response, times=1)
                tap("حدّث المفضلة")
                expect(dialog).to_contain_text(
                    "تعذّر الاتصال. حاول تاني بنفس الاختيارات."
                )
                tap("حدّث المفضلة")
                expect(dialog).to_contain_text("اتحفظت اختياراتك")
                tap("رجوع")
                expect(dialog).to_contain_text("من غير سكر")
                tap("إزالة من المفضلة")
                expect(dialog).to_contain_text("لسه مفيش اختيارات")
                tap("تصفّح المنيو")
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
                page.locator(".branch-jump summary").click()
                page.locator(".branch-jump input").fill(str(other))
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

                def process_upload() -> None:
                    try:
                        call_command("photo_worker", once=True)
                    finally:
                        connections.close_all()

                with page.expect_response(
                    lambda r: r.url.endswith("/photos/") and r.request.method == "POST"
                ) as received:
                    page.locator("input[type=file]").set_input_files(
                        {
                            "name": "sample.png",
                            "mimeType": "image/png",
                            "buffer": sample(),
                        }
                    )
                self.assertEqual(received.value.status, 200)
                with ThreadPoolExecutor(max_workers=1) as pool:
                    pool.submit(process_upload).result()
                click("خلفية داكنة")
                click("عزل الخلفية")
                expect(page.locator(".upload .samples img")).to_have_count(3)
                for preview in page.locator(".upload .samples img").all():
                    preview.scroll_into_view_if_needed()
                    preview.evaluate("i=>i.decode()")
                self.assertTrue(
                    page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                )
                if os.getenv("PHOTO_CAPTURE") == "1":
                    page.locator(".upload").screenshot(
                        path=Path(__file__).resolve().parents[2]
                        / "docs/design/admin/review.png"
                    )
                click("استخدم العزل بعد مراجعة الحواف")
                click("حفظ")
                expect(page.locator("article .cut")).to_be_visible()
                session = page.context.new_cdp_session(page)
                session.send("Network.enable")
                page.evaluate("performance.clearResourceTimings()")
                session.send("Network.setCacheDisabled", {"cacheDisabled": True})
                session.send(
                    "Network.emulateNetworkConditions",
                    {
                        "offline": False,
                        "latency": 400,
                        "downloadThroughput": 50000,
                        "uploadThroughput": 50000,
                    },
                )
                click("معاينة العميل")
                expect(page.locator("article")).to_contain_text("88.00")
                image = page.locator("article img")
                image.scroll_into_view_if_needed()
                image.evaluate("i=>i.decode()")
                self.assertIn("cut-96.webp", image.evaluate("i=>i.currentSrc"))
                measured = image.evaluate(
                    "i=>performance.getEntriesByName(i.currentSrc).at(-1).encodedBodySize"
                )
                self.assertGreater(measured, 0)
                if os.getenv("PHOTO_CAPTURE") == "1":
                    print("Transferred WebP bytes", measured)
                session.detach()
                click("إدارة المنيو")
                click("مراجعة ونشر")
                expect(page.locator(".approval button")).to_be_disabled()
                page.locator(".approval input").check()
                page.route("**/releases/", drop_response, times=1)
                click("نشر المسودة")
                click("إعادة المحاولة")
                expect(page.locator(".adm-content header")).to_contain_text(
                    "الإصدار النشط 1"
                )
                click("العودة للمسودة")
                click("تعديل")
                page.locator("[name=sizePrice]").fill("99")
                click("حفظ")
                click("مراجعة ونشر")
                expect(page.locator(".changed-fields")).to_contain_text(
                    "الأحجام وأسعارها"
                )
                expect(page.locator(".compare-release>div").first).to_contain_text(
                    "88.00"
                )
                expect(page.locator(".compare-release>div").last).to_contain_text(
                    "99.00"
                )
                self.assertTrue(
                    page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                )
                page.set_viewport_size({"width": 1440, "height": 900})
                for img in page.locator(".compare-release img").all():
                    img.scroll_into_view_if_needed()
                    img.evaluate("i=>i.decode()")
                if os.getenv("RELEASE_CAPTURE") == "1":
                    page.evaluate("document.fonts.ready")
                    page.screenshot(
                        path=Path(__file__).resolve().parents[2]
                        / "docs/design/admin/releases.png",
                        full_page=True,
                    )
                page.locator(".approval input").check()
                click("نشر المسودة")
                expect(page.locator(".adm-content header")).to_contain_text(
                    "الإصدار النشط 2"
                )
                page.locator("aside button").filter(has_text="إصدار 1").click()
                expect(page.locator(".compare-release>div").last).to_contain_text(
                    "88.00"
                )
                page.locator(".approval input").check()
                click("استعادة الإصدار")
                expect(page.locator(".adm-content header")).to_contain_text(
                    "الإصدار النشط 3"
                )
                click("العودة للمسودة")
                expect(page.locator("article")).to_contain_text("99.00")
                customer.reload()
                expect(customer.get_by_role("searchbox")).to_be_visible()
                expect(customer.locator("article")).to_have_count(0)
                customer.close()
                page.locator(".adm-logout").click()
                expect(page.locator("[name=username]")).to_be_visible()
            finally:
                browser.close()
