from django.urls import path

from . import management, staff
from .catalog import catalog
from .photos import photos
from .views import branch_detail

media = "api/v1/management/<uuid:grant_id>/catalog/<uuid:branch_id>/photos/"
branch_menu = "api/v1/management/<uuid:grant_id>/catalog/<uuid:branch_id>/"
urlpatterns = [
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
]
