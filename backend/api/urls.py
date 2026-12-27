from django.urls import path

from . import staff
from .views import branch_detail

urlpatterns = [
    path("api/v1/staff/session/", staff.session),
    path("api/v1/staff/login/", staff.sign_in),
    path("api/v1/staff/branch/", staff.select_branch),
    path("api/v1/staff/logout/", staff.sign_out),
    path("api/v1/branches/<uuid:branch_id>/", branch_detail),
]
