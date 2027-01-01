"""Loopback preview and browser tests only. Production routes stay separate."""

from pathlib import Path

from django.urls import path
from django.views.static import serve

from .urls import urlpatterns as api_routes

ROOT = Path(__file__).resolve().parents[2]
urlpatterns = [*api_routes]
MENU = ROOT / "frontend" / "menu" / "dist" / "site"
urlpatterns += [
    path("menu/", serve, {"document_root": MENU, "path": "index.html"}),
    path("menu/<path:path>", serve, {"document_root": MENU}),
]
