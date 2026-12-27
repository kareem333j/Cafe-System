from django.urls import path

from . import management, staff
from .catalog import catalog
from .views import branch_detail

urlpatterns = [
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
