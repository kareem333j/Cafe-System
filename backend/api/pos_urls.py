"""Loopback preview and browser tests only. Production routes stay separate."""

from pathlib import Path

from django.urls import path
from django.views.static import serve

from .urls import urlpatterns as api_routes

SITE = Path(__file__).resolve().parents[2] / "desktop" / "pos" / "dist" / "site"
urlpatterns = [
    *api_routes,
    path("pos/", serve, {"document_root": SITE, "path": "index.html"}),
    path("pos/<path:path>", serve, {"document_root": SITE}),
]
