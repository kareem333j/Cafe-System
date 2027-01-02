from django.urls import path

from . import floor, management, staff
from .activation import activation
from .backups import backup
from .catalog import catalog
from .counter import counter, counter_image
from .customer import customer
from .demo_assets import demo
from .hybrid import consent, initial_sync
from .orders import orders
from .partners import partners
from .payroll import payroll
from .photos import photos
from .preparation import preparation
from .public_menu import browse
from .receipt import (
    management_receipt,
    management_receipt_logo,
    staff_receipt_logo,
)
from .sales import sales
from .seller import seller
from .showcase import asset, home, owner, workspace
from .sync import expense_sync
from .team import team
from .views import branch_detail
from .visit_menu import visit_menu

media = "api/v1/management/<uuid:grant_id>/catalog/<uuid:branch_id>/photos/"
branch_menu = "api/v1/management/<uuid:grant_id>/catalog/<uuid:branch_id>/"
layout = "api/v1/management/<uuid:grant_id>/floor/<uuid:branch_id>/"
work = "api/v1/staff/<uuid:branch>/preparation/"
visit = "api/v1/customer/orders/<uuid:target>/menu/"
public_branch_menu = "api/v1/<slug:site>/branches/<slug:branch>/menu"
urlpatterns = [
    path("", home),
    path("owner/", owner),
    path("manage/", workspace),
    path("manage/<path:path>", asset),
    path("pos/", workspace, {"station": True}),
    path("pos/<path:path>", asset, {"station": True}),
    path("demo/", demo),
    path("demo/<path:asset>", demo),
    path("api/v1/management/<uuid:grant_id>/backup/", backup),
    path("control/", seller),
    path("control/invite/", seller, {"invite": True}),
    path("api/v1/platform/activation/", activation),
    path("api/v1/platform/expense-sync/", expense_sync),
    path("api/v1/platform/initial-sync/", initial_sync),
    path("api/v1/management/<uuid:grant_id>/hybrid/", consent),
    path(
        "api/v1/management/<uuid:grant_id>/public-menu/<uuid:public_branch>/",
        management.setup,
    ),
    path("api/v1/customer/service/", orders, {"service": True}),
    path("api/v1/management/<uuid:grant_id>/sales/<uuid:branch>/", sales),
    path(
        "api/v1/management/<uuid:grant_id>/sales/<uuid:branch>/<str:day>/month/",
        sales,
        {"monthly": True},
    ),
    path("api/v1/management/<uuid:grant_id>/sales/<uuid:branch>/<str:day>/", sales),
    path(
        "api/v1/management/<uuid:grant_id>/payroll/<uuid:branch>/<str:period>/", payroll
    ),
    path(
        "api/v1/management/<uuid:grant_id>/partners/<uuid:branch>/<str:period>/",
        partners,
    ),
    path(
        "api/v1/management/<uuid:grant_id>/partners/<uuid:branch>/<str:period>/summary/",
        partners,
        {"summary": True},
    ),
    path("api/v1/management/<uuid:grant_id>/team/<uuid:branch>/", team),
    path("api/v1/staff/<uuid:branch>/counter/logo/", staff_receipt_logo),
    path(
        "api/v1/management/<uuid:grant_id>/receipt/<uuid:branch_id>/",
        management_receipt,
    ),
    path(
        "api/v1/management/<uuid:grant_id>/receipt/<uuid:branch_id>/logo/",
        management_receipt_logo,
    ),
    path("api/v1/staff/<uuid:branch>/counter/", counter),
    path(
        "api/v1/staff/<uuid:branch>/counter/image/<uuid:target>/<int:index>/",
        counter_image,
    ),
    path(
        "api/v1/staff/<uuid:branch>/counter/photo/<uuid:target>/",
        counter_image,
        {"menu_item": True},
    ),
    path(visit, visit_menu),
    path(visit + "lines/<int:index>/", visit_menu),
    path(visit + "<uuid:edition>/<uuid:item>/<int:width>.<str:fmt>/", visit_menu),
    path(work, preparation),
    path(work + "<str:station>/", preparation),
    path(work + "<str:station>/<uuid:target>/<int:index>/image/", preparation),
    path("api/v1/customer/orders/", orders),
    path("api/v1/staff/<uuid:branch>/orders/", orders),
    path("api/v1/customer/", customer),
    path("api/v1/customer/favorites/", customer, {"favorites": True}),
    path("api/v1/customer/history/", customer, {"history": True}),
    path("api/v1/customer/quote/", customer, {"cart": True}),
    path("api/v1/customer/<uuid:edition>/<uuid:item>/<int:width>.<str:fmt>/", customer),
    path(layout, floor.management),
    path(layout + "<uuid:code_id>/", floor.management),
    path("api/v1/scan/", floor.scan),
    path(branch_menu + "releases/", catalog, {"section": "releases"}),
    path(branch_menu + "releases/<uuid:edition>/", catalog, {"section": "releases"}),
    path(branch_menu + "published/", catalog, {"section": "published"}),
    path(media, photos),
    path(media + "<uuid:photo_id>/", photos),
    path(media + "<uuid:photo_id>/<str:file>/", photos),
    path("api/v1/management/<uuid:grant_id>/catalog/<uuid:branch_id>/", catalog),
    path("api/v1/management/session/", management.setup),
    path("api/v1/management/login/", management.sign_in),
    path("api/v1/management/logout/", staff.sign_out),
    path("api/v1/management/<uuid:grant_id>/", management.setup),
    path("api/v1/staff/session/", staff.session),
    path("api/v1/staff/login/", staff.sign_in),
    path("api/v1/staff/branch/", staff.select_branch),
    path("api/v1/staff/logout/", staff.sign_out),
    path("api/v1/branches/<uuid:branch_id>/", branch_detail),
    path("api/v1/<slug:site>/", browse),
    path("api/v1/<slug:site>/menu", browse, {"page": True}),
    path(public_branch_menu, browse),
    path(
        public_branch_menu + "/<uuid:edition>/<uuid:item>/<int:width>.<str:fmt>/",
        browse,
    ),
]
