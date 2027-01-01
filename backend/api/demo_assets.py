from pathlib import Path

from django.http import FileResponse, Http404, HttpRequest
from django.views.decorators.http import require_safe

SITE = Path(__file__).resolve().parents[2] / "desktop" / "pos" / "dist" / "site"
MEDIA = Path(__file__).resolve().parents[2] / "frontend" / "menu" / "dist" / "site"
DEMO_IMAGES = frozenset(
    f"media/{name}-{width}.webp"
    for name in ("latte", "cappuccino", "croissant", "cheesecake")
    for width in (160, 320)
)
DEMO_FILES = DEMO_IMAGES | frozenset(
    (
        "pos.css",
        "arabic.woff2",
        "latin.woff2",
        "shell/demo.js",
        "shell/position.js",
        "shell/register.js",
        "shell/pricing.js",
        "shell/controls.js",
        "shell/ar.js",
        "shell/showroom.js",
    )
)


@require_safe
def demo(request: HttpRequest, asset: str = "") -> FileResponse:
    if asset and asset not in DEMO_FILES:
        raise Http404
    try:
        folder = MEDIA if asset in DEMO_IMAGES else SITE
        response = FileResponse((folder / (asset or "demo.html")).open("rb"))
    except FileNotFoundError as error:
        raise Http404 from error
    response["Content-Security-Policy"] = (
        "default-src 'self'; connect-src 'none'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    )
    response["Cache-Control"] = "no-cache"
    return response
