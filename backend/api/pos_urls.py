"""Loopback preview and browser tests only. Production routes stay separate."""

from pathlib import Path

from django.urls import path
from django.views.static import serve

from .urls import urlpatterns as api_routes

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "desktop" / "pos" / "dist" / "site"
urlpatterns = [
    *api_routes,
    path("pos/", serve, {"document_root": SITE, "path": "index.html"}),
    path("pos/<path:path>", serve, {"document_root": SITE}),
]

ADMIN = ROOT / "frontend" / "admin" / "dist" / "site"
urlpatterns += [
    path("manage/", serve, {"document_root": ADMIN, "path": "index.html"}),
    path("manage/<path:path>", serve, {"document_root": ADMIN}),
]

MENU = ROOT / "frontend" / "menu" / "dist" / "site"
urlpatterns += [
    path("menu/", serve, {"document_root": MENU, "path": "index.html"}),
    path("menu/<path:path>", serve, {"document_root": MENU}),
]
