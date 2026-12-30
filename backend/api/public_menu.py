from hashlib import sha256
from pathlib import Path
from uuid import UUID

from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseNotFound, JsonResponse
from django.utils.cache import get_conditional_response
from django.utils.html import json_script
from django.utils.http import quote_etag
from django.views.decorators.http import require_safe

from core.src.modules.catalog.domain.menu import Missing
from core.src.modules.catalog.infrastructure.menu import Menu
from core.src.modules.catalog.infrastructure.releases import (
    public_photo,
    published_snapshot,
)
from core.src.modules.tenancy.infrastructure.routes import directory, resolve_branch
from core.src.modules.tenancy.infrastructure.scope import bind_branch

SITE = Path(__file__).resolve().parents[2] / "frontend" / "menu" / "dist" / "site"


def listing(menu: Menu) -> JsonResponse:
    release, snapshot = published_snapshot(menu)
    items = []
    for row in snapshot["items"]:
        details = row["details"]
        image = str(details["image"])
        fields = {
            k: details[k]
            for k in (
                "name",
                "description",
                "price",
                "state",
                "sizes",
                "extras",
                "allergens",
            )
        }
        fields["image"] = "public:" + image.split(":")[1] if ":" in image else image
        items.append(dict(id=row["id"], category=row["category"], details=fields))
    return JsonResponse(
        dict(
            id=release.pk,
            items=items,
            categories=[
                dict(id=c["id"], name=c["name"]) for c in snapshot["categories"]
            ],
        )
    )


@require_safe
def browse(
    request: HttpRequest,
    site: str,
    branch: str = "",
    page: bool = False,
    edition: UUID | None = None,
    item: UUID | None = None,
    width: int = 0,
    fmt: str = "",
) -> HttpResponse:
    response: HttpResponse
    try:
        with transaction.atomic(durable=True):
            if not branch:
                info = directory(site)
                if page:
                    html = (SITE / "index.html").read_text(encoding="utf-8")
                    payload = json_script(info, "menu-directory")
                    response = HttpResponse(
                        html.replace("</head>", payload + "</head>", 1)
                    )
                else:
                    response = JsonResponse(info)
            else:
                tenant, target = resolve_branch(site, branch)
                bind_branch(tenant, target)
                menu = Menu(tenant, target)
                if edition and item:
                    response = HttpResponse(
                        public_photo(menu, edition, item, width, fmt),
                        content_type="image/" + fmt,
                    )
                else:
                    response = listing(menu)
    except (ValueError, Missing, FileNotFoundError):
        return HttpResponseNotFound(headers={"Cache-Control": "no-store"})
    digest = sha256(request.path.encode())
    digest.update(response.content)
    tag = quote_etag(digest.hexdigest())
    response["ETag"] = tag
    response["Cache-Control"] = "private, no-cache"
    return get_conditional_response(request, etag=tag, response=response) or response
