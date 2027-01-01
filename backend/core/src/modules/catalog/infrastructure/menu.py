import json
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID

from ..domain.menu import (
    Conflict,
    Missing,
    current_details,
    estimate,
    identifier,
    product,
    text,
    version,
)
from ..models import CatalogEvent, Category, Photo, Product
from .photos import checked, duplicate


@dataclass(frozen=True)
class Menu:
    tenant: UUID
    branch: UUID

    def snapshot(self, customer: bool) -> dict[str, object]:
        rows = Product.objects.filter(
            tenant_id=self.tenant, branch_id=self.branch
        ).order_by("id")
        if customer:
            rows = rows.exclude(details__state="hidden")
        items = [
            dict(
                id=p.id,
                category=p.category_id,
                details=current_details(p.details),
                version=p.version,
                orderable=p.details["state"] == "available",
            )
            for p in rows
        ]
        used = {i["category"] for i in items}
        categories = [
            dict(id=c.id, name=c.name, version=c.version)
            for c in Category.objects.filter(
                tenant_id=self.tenant, branch_id=self.branch
            ).order_by("name")
            if not customer or c.id in used
        ]
        return dict(branch=self.branch, categories=categories, items=items)

    def get_item(self, data: dict[str, object]) -> Product:
        row = Product.objects.filter(
            pk=identifier(data["id"]), tenant_id=self.tenant, branch_id=self.branch
        ).first()
        if not row:
            raise Missing
        version(data["version"], row.version)
        return row

    def category(self, value: object) -> Category:
        section = Category.objects.filter(
            pk=identifier(value), tenant_id=self.tenant, branch_id=self.branch
        ).first()
        if not section:
            raise Missing
        return section

    def create_batch(self, rows: object) -> Product:
        # The caller holds the branch lock for the entire transaction.
        if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
            raise ValueError
        pending: list[Product] = []
        categories: set[UUID] = set()
        images: list[tuple[UUID, str]] = []
        names: set[tuple[UUID, str]] = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"category", "details"}:
                raise ValueError
            category = identifier(row["category"])
            details = product(row["details"])
            name = (category, str(details["name"]).casefold())
            if name in names:
                raise Conflict
            names.add(name)
            categories.add(category)
            image = str(details["image"])
            if ":" in image:
                key, mode = image.split(":")
                images.append((identifier(key), mode))
            pending.append(
                Product(
                    tenant_id=self.tenant,
                    branch_id=self.branch,
                    category_id=category,
                    details=details,
                )
            )
        if Category.objects.filter(
            tenant_id=self.tenant, branch_id=self.branch, pk__in=categories
        ).count() != len(categories):
            raise Missing
        if images:
            manifests = dict(
                Photo.objects.filter(
                    tenant_id=self.tenant,
                    branch_id=self.branch,
                    status="ready",
                    pk__in=[key for key, _ in images],
                ).values_list("pk", "manifest")
            )
            if any(
                mode + "-96.webp" not in manifests.get(key, {}).get("files", {})
                for key, mode in images
            ):
                raise Missing
        existing = Product.objects.filter(
            tenant_id=self.tenant, branch_id=self.branch, category_id__in=categories
        ).values_list("category_id", "details__name")
        if any(
            (category, str(name).casefold()) in names
            for category, name in existing.iterator()
        ):
            raise Conflict
        Product.objects.bulk_create(pending)
        return pending[0]

    def apply(
        self,
        uid: int,
        key: UUID,
        data: dict[str, object],
        load_source: Callable[[], tuple[str, dict[str, object], Photo | None]],
    ) -> dict[str, object]:
        kind = text(data["kind"], 20)
        if kind == "quote" and set(data) == {"kind", "id", "version", "size", "extras"}:
            item = self.get_item(data)
            return dict(
                price=estimate(
                    current_details(item.details), data["size"], data["extras"]
                ),
                currency="EGP",
            )
        digest = sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        prior = CatalogEvent.objects.filter(
            tenant_id=self.tenant, branch_id=self.branch, actor_id=uid, request_id=key
        ).first()
        if prior:
            if prior.digest != digest:
                raise Conflict
            return dict(id=prior.target, version=prior.version)
        edit = {"id", "version"} if "id" in data else set()
        target: Category | Product
        if kind == "bulk" and set(data) == {"kind", "items"}:
            target = self.create_batch(data["items"])
        elif kind == "category" and set(data) == {"kind", "name"} | edit:
            section = Category(tenant_id=self.tenant, branch_id=self.branch)
            if edit:
                section = self.category(data["id"])
                version(data["version"], section.version)
                section.version += 1
            section.name = text(data["name"])
            if (
                Category.objects.filter(
                    tenant_id=self.tenant,
                    branch_id=self.branch,
                    name__iexact=section.name,
                )
                .exclude(pk=section.pk)
                .exists()
            ):
                raise Conflict
            target = section
        elif kind == "product" and set(data) == {"kind", "category", "details"} | edit:
            item = (
                self.get_item(data)
                if edit
                else Product(tenant_id=self.tenant, branch_id=self.branch)
            )
            item.category = self.category(data["category"])
            item.details = product(data["details"])
            checked(self.tenant, self.branch, item.details["image"])
            if edit:
                item.version += 1
            target = item
        elif kind == "state" and set(data) == {"kind", "id", "version", "state"}:
            item = self.get_item(data)
            item.details = product({**item.details, "state": data["state"]})
            item.version += 1
            target = item
        elif kind == "copy" and set(data) == {
            "kind",
            "source",
            "id",
            "version",
            "changes",
        }:
            changes = data["changes"]
            if not isinstance(changes, dict):
                raise ValueError
            name, details, photo = load_source()
            values = product({**details, **changes})
            if photo and values["image"] == details["image"]:
                values["image"] = duplicate(
                    photo, self.tenant, self.branch, str(values["image"]).split(":")[1]
                )
            checked(self.tenant, self.branch, values["image"])
            existing = Category.objects.filter(
                tenant_id=self.tenant, branch_id=self.branch, name__iexact=name
            ).first()
            local = existing or Category.objects.create(
                tenant_id=self.tenant, branch_id=self.branch, name=name
            )
            target = Product(
                tenant_id=self.tenant,
                branch_id=self.branch,
                category=local,
                details=values,
            )
        else:
            raise ValueError
        if kind != "bulk":
            target.save()
        CatalogEvent.objects.create(
            tenant_id=self.tenant,
            branch_id=self.branch,
            actor_id=uid,
            request_id=key,
            digest=digest,
            target=target.pk,
            version=target.version,
            action=kind,
        )
        return dict(id=target.pk, version=target.version)
