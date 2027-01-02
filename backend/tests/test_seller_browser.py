import json
import os
import secrets
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import Permission, User
from django.test import LiveServerTestCase, override_settings
from playwright.sync_api import expect, sync_playwright


@override_settings(
    MIDDLEWARE=["api.device.require_device", *settings.MIDDLEWARE],
    ROOT_URLCONF="api.pos_urls",
    STATIC_URL="/static/",
    DESKTOP_KEYS=("c" * 64,),
)
class SellerBrowser(LiveServerTestCase):
    def test_owner_workspace(self) -> None:
        from uuid import uuid4

        from django.db import transaction

        from core.src.modules.identity.models import ManagementGrant
        from core.src.modules.tenancy.infrastructure.setup import save, scope
        from core.src.modules.tenancy.models import Tenant

        from .test_setup import branch

        password = secrets.token_urlsafe()
        user = User.objects.create_user("manager.web", password=password)
        tenant = Tenant.objects.create(name="Roastery", plan="pro")
        own = ManagementGrant.objects.create(user=user, tenant=tenant, owner=True)
        with transaction.atomic():
            scope(tenant.pk, own.pk, None)
            save(tenant.pk, None, own.pk, user.pk, uuid4(), branch())
        with sync_playwright() as p:
            edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
            browser = p.chromium.launch(
                executable_path=os.getenv("POS_BROWSER_PATH")
                or (str(edge) if edge.is_file() else None)
            )
            try:
                page = browser.new_page(viewport={"width": 390, "height": 844})
                page.set_default_timeout(6500)
                page.goto(self.live_server_url + "/owner/")
                page.locator("[name=username]").fill(user.username)
                page.locator("[name=password]").fill(password)
                page.keyboard.press("Enter")
                expect(page.locator(".sales-panel")).to_contain_text("Dokki")
                expect(page.locator(".adm-dock button")).to_have_count(8)
                page.locator(".owner-compare summary").click()
                page.locator(".compare-actions button").click()
                expect(page.locator(".compare-row")).to_have_count(2)
                page.keyboard.press("Control+k")
                expect(page.locator(".fast-pages")).to_be_visible()
                page.keyboard.press("Escape")
                for i in (0, 2, 3, 4, 5, 6, 7, 1):
                    page.locator(".adm-dock button").nth(i).click()
                    if i == 6:
                        picker = page.locator("#finance-pages")
                        expect(picker.locator("button")).to_have_count(3)
                        expect(picker).to_be_visible()
                        page.keyboard.press("Escape")
                        expect(picker).not_to_be_visible()
                        page.locator(".adm-dock button").nth(i).click()
                        picker.get_by_text("الشركاء", exact=True).click()
                    expect(page.locator(".adm-dock button").nth(i)).to_have_attribute(
                        "aria-current", "page"
                    )
                    page.wait_for_load_state("networkidle")
                    for width in (320, 390, 768, 1366):
                        page.set_viewport_size({"width": width, "height": 840})
                        self.assertTrue(
                            page.locator(".adm-dock").evaluate(
                                "el=>el.scrollWidth<=el.clientWidth+1"
                            ),
                            (i, width),
                        )
                        if i in (0, 6):
                            financial = page.locator(".fn")
                            expect(
                                financial.locator(
                                    ".fn-metrics" if i == 0 else ".fn-person"
                                ).first
                            ).to_be_visible()
                            self.assertTrue(
                                financial.evaluate(
                                    "el=>el.clientWidth>=innerWidth*0.75"
                                ),
                                (i, width),
                            )
                        self.assertTrue(
                            page.evaluate(
                                "document.documentElement.scrollWidth<=innerWidth+1"
                            ),
                            (
                                i,
                                width,
                                page.evaluate("document.documentElement.scrollWidth"),
                            ),
                        )
                    if i == 6:
                        finance = page.locator(".fn")
                        expect(finance.locator(".fn-person")).to_have_count(1)
                        finance.get_by_role(
                            "button", name="إضافة شريك", exact=True
                        ).click()
                        partner_password = secrets.token_urlsafe()
                        for field, value in [
                            ("name", "Hana"),
                            ("username", "second.owner"),
                            ("password", partner_password),
                            ("confirm", partner_password),
                            ("current", password),
                        ]:
                            finance.locator(f"[name={field}]").fill(value)
                        finance.get_by_role("button", name="حفظ", exact=True).click()
                        expect(finance.locator(".fn-person")).to_have_count(2)
                        finance.get_by_role(
                            "button", name="بالتناوب", exact=True
                        ).click()
                        expect(
                            finance.locator(".fn-calendar span").first
                        ).to_be_visible()
                        expect(
                            finance.locator(".fn-calendar span").nth(7)
                        ).to_contain_text("Hana")
                        if os.getenv("COUNTER_CAPTURE"):
                            page.evaluate("window.scrollTo(0,0)")
                            page.screenshot(
                                path=Path(os.environ["COUNTER_CAPTURE"])
                                / "partners.png"
                            )
                            page.set_viewport_size({"width": 390, "height": 850})
                            page.screenshot(
                                path=Path(os.environ["COUNTER_CAPTURE"])
                                / "partners-mobile.png"
                            )
                            page.set_viewport_size({"width": 1366, "height": 840})
                        finance.locator("form select").last.select_option("yes")
                        finance.get_by_role("button", name="حفظ التوزيع").click()
                        expect(finance.locator(".fn-caption")).to_contain_text(
                            "بالتناوب"
                        )
                        expect(finance.locator(".fn-tabs")).to_have_count(0)
                        trigger = page.locator('.adm-dock button[data-page="partners"]')
                        picker = page.locator("#finance-pages")
                        trigger.click()
                        for width in (320, 390, 768, 1366):
                            page.set_viewport_size({"width": width, "height": 840})
                            expect(picker).to_be_in_viewport(ratio=1)
                            if os.getenv("COUNTER_CAPTURE") and width in (390, 1366):
                                page.screenshot(
                                    path=Path(os.environ["COUNTER_CAPTURE"])
                                    / f"nav-{width}.png"
                                )
                        picker.get_by_text("المشتريات والتلفيات").click()
                        expect(finance.locator("h2")).to_have_text(
                            "المشتريات والتلفيات"
                        )
                        expect(finance.locator(".fn-person")).to_have_count(0)
                        expect(finance.locator(".fn-tabs button")).to_have_count(2)
                        finance.locator(".fn-tabs").get_by_text("التلفيات").click()
                        finance.locator("[name=name]").fill("Beans")
                        finance.locator("[name=amount]").fill("25.20")
                        finance.locator("[name=replacement]").fill("30")
                        finance.get_by_role("button", name="تسجيل حركة").click()
                        expect(finance.locator(".fn-tabs button").last).to_contain_text(
                            "25.20"
                        )
                        expect(
                            finance.locator(".fn-tabs button").first
                        ).to_contain_text("30.00")
                        page.reload()
                        expect(page.locator(".fn-entry")).to_contain_text("Beans")
                        finance.locator(".fn-tabs").get_by_text("المشتريات").click()
                        expect(page.locator(".fn-entry")).to_contain_text("شراء بديل")
                        finance.get_by_role("button", name="معاينة وتصدير").click()
                        expect(page.locator(".fn-paper")).to_contain_text("Beans")
                        expect(
                            page.locator(".fn-paper [data-kind=net] strong")
                        ).to_have_text("-55.20")
                        page.locator(".fn-controls select").select_option(index=1)
                        page.emulate_media(media="print")
                        expect(page.locator(".fn-paper")).to_be_visible()
                        self.assertGreater(
                            len(page.pdf(prefer_css_page_size=True)), 5000
                        )
                        page.emulate_media(media="screen")
                        page.keyboard.press("Escape")
                        trigger.click()
                        picker.get_by_text("الإعلانات والتجديدات").click()
                        expect(finance.locator("h2")).to_have_text(
                            "الإعلانات والتجديدات"
                        )
                        expect(finance.locator(".fn-tabs button")).to_have_count(2)
                        finance.locator(".fn-tabs").get_by_text("التجديدات").click()
                        page.reload()
                        expect(
                            finance.locator(".fn-tabs [aria-pressed=true]")
                        ).to_contain_text("التجديدات")
                        expect(finance.locator(".fn-person")).to_have_count(0)
                        expect(finance.locator(".fn-tabs")).not_to_contain_text(
                            "التلفيات"
                        )
                    if i == 7:
                        payroll = page.locator(".hr")
                        add = payroll.get_by_role("button", name="إضافة موظف")
                        expect(add).to_be_disabled()
                        payroll.get_by_role("button", name="إضافة قسم").click()
                        payroll.locator("input[name=department]").fill("Bar")
                        submit = payroll.locator("button[type=submit]")
                        submit.click()
                        add.click()
                        expect(payroll.locator("input[readonly]")).to_have_value("001")
                        payroll.locator("select[name=department]").select_option("Bar")
                        for name, value in (
                            ("job", "باريستا"),
                            ("salary", "15000"),
                            ("name", "Hana"),
                        ):
                            payroll.locator(f"[name={name}]").fill(value)
                        payroll.locator("button[type=submit]").click()
                        expect(payroll.locator("h1")).to_have_text("Hana")
                        page.reload()
                        expect(payroll.locator("h1")).to_have_text("Hana")
                        summary = payroll.locator(".hr-summary")
                        expect(summary.locator("dd")).to_have_count(10)
                        for width in (320, 390, 768, 1024, 1464):
                            page.set_viewport_size({"width": width, "height": 880})
                            self.assertTrue(
                                summary.evaluate("""el => el.scrollWidth <= el.clientWidth + 1 &&
                                [...el.querySelectorAll('dt')].every(dt => Math.abs(
                                dt.getBoundingClientRect().right - dt.nextElementSibling.querySelector('bdi').getBoundingClientRect().right
                                ) < 2)"""),
                                width,
                            )
                        payroll.get_by_text("إضافة حركة", exact=False).click()
                        payroll.locator("[name=units]").fill("12.50")
                        payroll.locator("button[type=submit]").click()
                        expect(payroll.locator(".hr-line")).to_contain_text("12.50")
                        payroll.get_by_text("مفردات الراتب", exact=True).click()
                        expect(payroll.locator(".hr-sheet")).to_contain_text("Hana")
                        payroll.locator(".hr-prefs select").nth(1).select_option(
                            "landscape"
                        )
                        payroll.get_by_text("حفظ التصميم للفرع", exact=True).click()
                        expect(payroll.locator('[role="status"]')).to_have_text(
                            "تم الحفظ"
                        )
                        self.assertTrue(
                            page.pdf(prefer_css_page_size=True).startswith(b"%PDF")
                        )
                        payroll.get_by_text("رجوع", exact=True).click()
                        payroll.get_by_role("button", name="رجوع").click()
                        payroll.get_by_text("تصميم وطباعة", exact=True).click()
                        expect(
                            payroll.locator(".hr-prefs select").nth(1)
                        ).to_have_value("landscape")
                        expect(payroll.locator(".hr-sheet")).to_contain_text(
                            "تقرير الرواتب"
                        )
                        expect(payroll.locator(".hr-sheet")).to_contain_text("Hana")
                        payroll.get_by_text("رجوع", exact=True).click()
                        self.assertTrue(
                            payroll.evaluate("""el=>[...el.querySelectorAll('.hr-label span')].every((h,i)=>
                            Math.abs(h.getBoundingClientRect().right - el.querySelector('.hr-row:not(.hr-label)').children[i].getBoundingClientRect().right)<2)""")
                        )
                        payroll.locator(".hr-row button").click()
                        payroll.get_by_role("button", name="تعديل الملف").click()
                        payroll.locator("[name=name]").fill("Hana A")
                        submit.click()
                        expect(payroll.locator("h1")).to_have_text("Hana A")
                        payroll.get_by_role("button", name="إيقاف الموظف").click()
                        submit.click()
                        payroll.get_by_role("button", name="إعادة للعمل").click()
                        submit.click()
                        expect(
                            payroll.get_by_role("button", name="إيقاف الموظف")
                        ).to_be_visible()
                        payroll.get_by_role("button", name="حذف الموظف").click()
                        submit.click()
                        add.click()
                        expect(payroll.locator("input[readonly]")).to_have_value("002")
                        page.keyboard.press("Escape")
                page.get_by_role("button", name="تعديل الاسم").click()
                page.locator("[name=tenant]").fill("Bean House")
                page.get_by_role("button", name="حفظ اسم المنشأة").click()
                expect(page.locator(".adm-content header")).to_contain_text(
                    "Bean House"
                )
                page.locator(".adm-topbar-end button.adm-logout").last.click()
                expect(page.locator("[name=username]")).to_be_visible()
            finally:
                browser.close()

    def test_bulk_menu(self) -> None:
        from uuid import uuid4

        from django.db import transaction

        from core.src.modules.identity.models import ManagementGrant
        from core.src.modules.tenancy.infrastructure.setup import save, scope
        from core.src.modules.tenancy.models import Tenant

        from .test_setup import branch

        password = secrets.token_urlsafe()
        user = User.objects.create_user("manager.web", password=password)
        tenant = Tenant.objects.create(name="Roastery", plan="pro")
        own = ManagementGrant.objects.create(user=user, tenant=tenant, owner=True)
        with transaction.atomic():
            scope(tenant.pk, own.pk, None)
            save(tenant.pk, None, own.pk, user.pk, uuid4(), branch())
        with sync_playwright() as p:
            edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
            browser = p.chromium.launch(
                executable_path=os.getenv("POS_BROWSER_PATH")
                or (str(edge) if edge.is_file() else None)
            )
            try:
                context = browser.new_context(viewport={"width": 390, "height": 844})
                page = context.new_page()
                page.set_default_timeout(6500)
                page.goto(self.live_server_url + "/owner/")
                page.locator("[name=username]").fill(user.username)
                page.locator("[name=password]").fill(password)
                page.keyboard.press("Enter")
                expect(page.locator(".sales-panel")).to_contain_text("Dokki")
                page.locator('[data-page="catalog"]').first.click()
                page.locator("[name=category]").fill("Coffee")
                page.get_by_role("button", name="إضافة قسم").click()
                page.get_by_role("button", name="إضافة جماعية").click()
                first = page.locator(".bulk-name").first
                first.evaluate("""input => {
                    const data = new DataTransfer();
                    data.setData('text/plain', 'Espresso\\t25\\nLatte\\t٤٥٫٥٠\\tCoffee');
                    input.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,clipboardData:data}));
                }""")
                expect(page.locator(".bulk-name")).to_have_count(2)
                page.locator(".bulk-name").last.fill("espresso")
                expect(page.locator(".bulk-bottom button")).to_be_disabled()
                page.locator(".bulk-name").last.fill("Latte")
                for width in (320, 768, 1024, 1440):
                    page.set_viewport_size({"width": width, "height": 850})
                    self.assertTrue(
                        page.locator(".bulk-line").first.evaluate(
                            "el => el.scrollWidth <= el.clientWidth+1"
                        ),
                        width,
                    )
                page.get_by_role("button", name="تخصيص الصنف").first.click()
                page.locator("[name=description]").fill("Double shot")

                def click(label: str) -> None:
                    page.get_by_role("button", name=label, exact=True).click()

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
                for width in (320, 390, 768, 1440):
                    page.set_viewport_size({"width": width, "height": 850})
                    self.assertTrue(
                        page.evaluate(
                            "document.documentElement.scrollWidth <= innerWidth+1"
                        ),
                        width,
                    )
                    if os.getenv("COUNTER_CAPTURE") and width in (390, 1440):
                        page.screenshot(
                            path=Path(os.environ["COUNTER_CAPTURE"])
                            / f"bulk-{width}.png",
                            full_page=True,
                        )
                page.reload()
                expect(page.locator("[name=description]")).to_have_value("Double shot")
                page.context.set_offline(True)
                page.locator("[name=price]").fill("32")
                page.context.set_offline(False)
                page.close()
                fresh = context.new_page()
                fresh.set_default_timeout(6500)
                fresh.goto(self.live_server_url + "/owner/")
                fresh.locator('[data-page="catalog"]').first.click()
                fresh.get_by_role("button", name="استكمال الدفعة").click()
                for field, value in [
                    ("price", "32"),
                    ("size", "كبير"),
                    ("milkName", "حليب شوفان"),
                    ("extra", "بندق"),
                    ("groupName", "النكهات"),
                ]:
                    expect(fresh.locator(f"[name={field}]").last).to_have_value(value)
                fresh.get_by_role("button", name="اعتماد الصنف في الدفعة").click()
                expect(fresh.locator(".bulk-price").first).to_have_value("32.00")
                expect(fresh.locator(".bulk-name").last).to_have_value("Latte")
                fresh.get_by_role("button", name="نسخ السطر").first.click()
                expect(fresh.locator(".bulk-choices")).to_have_count(2)
                fresh.get_by_role("button", name="حذف السطر").nth(1).click()
                expect(fresh.locator(".bulk-name")).to_have_count(2)
                from playwright.sync_api import Route

                def interrupt(route: Route) -> None:
                    result = route.fetch()
                    self.assertEqual(result.status, 200)
                    route.abort()

                fresh.route("**/catalog/*/", interrupt, times=1)
                fresh.locator(".bulk-bottom button").click()
                expect(fresh.locator(".bulk-bottom")).to_contain_text("الرد ما وصلش")
                fresh.reload()
                fresh.get_by_role("button", name="تأكيد الحفظ بنفس الطلب").click()
                expect(fresh.locator(".prod-card")).to_have_count(2)
                expect(fresh.get_by_role("button", name="إضافة جماعية")).to_be_visible()
                fresh.reload()
                expect(fresh.locator(".prod-card")).to_have_count(2)
                fresh.locator(".prod-card").filter(has_text="Espresso").get_by_role(
                    "button", name="تعديل", exact=True
                ).click()
                expect(fresh.locator("[name=milkName]")).to_have_value("حليب شوفان")
                expect(fresh.locator("[name=groupName]")).to_have_value("النكهات")
                expect(fresh.locator("[name=size]")).to_have_value("كبير")
                expect(
                    fresh.locator("[name=conflictRight] option:checked")
                ).to_have_text("سكر اتنين")
                fresh.get_by_role("button", name="إلغاء", exact=True).click()
                # Exercise the WebView message contract across a private-storage reset.
                fresh.add_init_script("""(() => {
                    const listeners = new Set();
                    window.cafeMenuDrafts = true;
                    Object.defineProperty(window.chrome,'webview',{value:{
                        addEventListener:(_,fn)=>listeners.add(fn),
                        removeEventListener:(_,fn)=>listeners.delete(fn),
                        postMessage:([kind,id,path,op,prior,value])=>{
                            const current = sessionStorage.getItem(path);
                            const ok = op==="read" || current===prior;
                            if(ok && op==="write") {
                                if(value===null) sessionStorage.removeItem(path);
                                else sessionStorage.setItem(path,value);
                            }
                            queueMicrotask(()=>listeners.forEach(fn=>fn({data:[kind,id,ok?"ok":"conflict",op==="read"?current:null]})));
                        }
                    }});
                })()""")
                fresh.reload()
                fresh.get_by_role("button", name="إضافة جماعية").click()
                fresh.locator(".bulk-name").fill("Mocha")
                fresh.locator(".bulk-price").fill("42")
                expect(fresh.locator(".bulk-summary")).to_contain_text("محفوظة")
                fresh.evaluate("localStorage.clear()")
                fresh.reload()
                expect(fresh.locator(".bulk-name")).to_have_value("Mocha")
                fresh.locator(".bulk-bottom button").click()
                expect(fresh.locator(".prod-card")).to_have_count(3)
                fresh.close()
            finally:
                browser.close()

    def test_demo_checkout(self) -> None:
        with sync_playwright() as p:
            edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
            browser = p.chromium.launch(
                executable_path=os.getenv("POS_BROWSER_PATH")
                or (str(edge) if edge.is_file() else None)
            )
            try:
                page = browser.new_page()
                sent: list[str] = []
                page.on(
                    "request",
                    lambda req: sent.append(req.url) if "/api/" in req.url else None,
                )
                page.goto(self.live_server_url + "/demo/")
                expect(page.locator(".product-card")).to_have_count(32)
                for width in (320, 390, 1024, 1440):
                    page.set_viewport_size({"width": width, "height": 760})
                    self.assertTrue(
                        page.evaluate("document.body.scrollWidth<=innerWidth")
                    )
                    self.assertTrue(
                        page.locator(".product-card").first.evaluate(
                            "(c)=>c.clientHeight>=c.scrollHeight-1 && c.clientHeight>110"
                        )
                    )
                page.locator(".product-pick").first.click()
                page.locator(".product-custom").nth(1).click()
                page.locator(".editor-footer button").last.click()
                page.locator(".basket-actions button").first.click()
                page.locator(".dialog-actions button").first.click()
                expect(page.locator(".picker-status")).to_contain_text("140.00")
                self.assertEqual(sent, [])
            finally:
                browser.close()

    def test_issue_and_redeem(self) -> None:
        password = secrets.token_urlsafe()
        seller = User.objects.create_user("publisher", password=password)
        seller.user_permissions.add(
            *Permission.objects.filter(
                content_type__app_label="platform",
                codename__in=["manage_subscriptions", "add_activationtrial"],
            )
        )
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
                self.assertEqual(page.locator("[name=otp]").count(), 0)
                with page.expect_response(
                    lambda r: r.request.method == "POST"
                ) as signin:
                    page.locator("[value=login]").click()
                self.assertEqual(
                    signin.value.status, 302, page.locator("body").inner_text()[:120]
                )
                page.locator("[name=standard]").fill("249.50")
                page.locator("[name=pro]").fill("399")
                page.locator("[name=period]").select_option("year")
                page.locator("[value=prices]").click()
                expect(page.locator("[name=standard]")).to_have_value("249.50")
                public = browser.new_page()
                public.goto(self.live_server_url + "/")
                expect(public.locator(".price").first).to_contain_text("249.50 EGP")
                expect(public.locator(".price").last).to_contain_text("399.00 EGP")
                public.emulate_media(reduced_motion="reduce")
                for width in (320, 390, 768, 1024, 1440):
                    public.set_viewport_size({"width": width, "height": 840})
                    self.assertTrue(
                        public.evaluate(
                            "document.documentElement.scrollWidth<=innerWidth"
                        )
                    )
                for step in range(1, 5):
                    public.locator(f"label[for=step{step}]").click()
                    expect(public.locator(".stage article:visible")).to_have_count(1)
                public.locator("details summary").first.click()
                public.reload()
                expect(public.locator("#step4")).to_be_checked()
                expect(public.locator("details").first).to_have_attribute("open", "")
                public.close()
                page.locator("[name=name]").fill("قهوة التحرير")
                page.locator("[name=username]").fill("tahrir.owner")
                page.locator("[value=issue]").click()
                expect(page.locator("#trial-key")).to_have_count(1)
                code = page.locator("#owner-code").inner_text()
                page.locator("a.primary").click()
                page.locator("summary").click()
                page.reload()
                expect(page.locator("details")).to_have_attribute("open", "")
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
                chosen = secrets.token_hex(4)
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
                station.add_init_script(
                    path=Path(__file__).resolve().parents[2]
                    / "desktop/pos/windows/station-navigation.js"
                )
                station.goto(self.live_server_url + "/manage/")
                station.locator("[name=username]").fill("tahrir.owner")
                station.locator("[name=password]").fill(chosen)
                station.keyboard.press("Enter")
                station.locator(".license-summary button").click(timeout=6000)
                expect(station.locator(".license-summary")).to_contain_text("Pro")
                with station.expect_download(timeout=5000) as pending:
                    station.evaluate("window.cafeNavigation.backup('failed')")
                saved = json.loads(pending.value.path().read_text(encoding="utf8"))
                self.assertEqual(saved["format"], "custom-cafe.branches.v1")
                self.assertEqual(saved["branches"], [])
                self.assertEqual(saved["cafe"], "قهوة التحرير")
                self.assertEqual(set(saved), {"format", "created", "cafe", "branches"})
                page.reload()
                expect(page.locator("summary")).to_contain_text("Pro")
                page.locator("[value=logout]").click()
                expect(page.locator("[value=login]")).to_be_visible()
            finally:
                browser.close()
