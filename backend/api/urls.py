from django.urls import path

from .views import branch_detail

urlpatterns = [path("api/v1/branches/<uuid:branch_id>/", branch_detail)]
