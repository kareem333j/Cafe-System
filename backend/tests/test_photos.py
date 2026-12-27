from typing import TYPE_CHECKING
from unittest.mock import patch

from django.db import transaction
from django.utils import timezone

from core.src.modules.tenancy.infrastructure.scope import bind_branch

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as HttpResponse
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from PIL import Image, ImageDraw

from core.src.modules.catalog.infrastructure.render import render
from core.src.modules.catalog.models import Photo
from worker.photos import sweep

from . import test_catalog


def sample(size: tuple[int, int] = (200, 300), alpha: int = 255) -> bytes:
    img = Image.new("RGBA", size, (255, 255, 255, 255 if alpha == 255 else 0))
    w, h = size
    ImageDraw.Draw(img).rectangle(
        (w // 4, h // 4, w * 3 // 4, h * 3 // 4), fill=(15, 82, 93, alpha)
    )
    if size == (200, 300) and alpha == 255:
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, 199, 299), fill="white")
        draw.polygon([(36, 52), (164, 52), (145, 270), (55, 270)], fill="#512c1e")
        draw.polygon([(41, 64), (159, 64), (141, 265), (59, 265)], fill="#bf6b37")
        draw.polygon([(45, 80), (155, 80), (148, 154), (52, 168)], fill="#dca96e")
        draw.ellipse((36, 34, 164, 79), fill="#59331d")
        draw.ellipse((41, 39, 159, 74), fill="#ffdfa6")
        draw.ellipse((56, 44, 144, 68), fill="#a4552d")
        draw.line([(66, 108), (74, 240)], fill="#ffdfa6", width=6)
        draw.rounded_rectangle((73, 116, 127, 182), 12, fill="#59331d")
        draw.ellipse((91, 134, 109, 163), fill="#ffdfa6")
        draw.line([(97, 134), (102, 162)], fill="#59331d", width=3)
    buffer = BytesIO()
    exif = Image.Exif()
    exif[270] = "private metadata"
    img.save(buffer, "PNG", exif=exif)
    return buffer.getvalue()


class RenderTests(SimpleTestCase):
    def test_shape_and_alpha(self) -> None:
        for size in [(150, 450), (450, 150), (220, 220)]:
            for alpha in [100, 255]:
                manifest, data = render(sample(size, alpha))
                with ZipFile(BytesIO(data)) as bundle:
                    mode = "full" if alpha == 100 else "cut"
                    if alpha == 100:
                        self.assertNotIn("cut-96.webp", bundle.namelist())
                    for edge in [96, 160, 320, 480, 720]:
                        raw = bundle.read(f"{mode}-{edge}.webp")
                        with Image.open(BytesIO(raw)) as im:
                            self.assertFalse(im.getexif())
                            self.assertLessEqual(max(im.size), min(edge, max(size)))
                            self.assertAlmostEqual(
                                im.width / im.height, size[0] / size[1], delta=0.06
                            )
                            self.assertEqual(im.getchannel("A").getpixel((0, 0)), 0)
                            self.assertEqual(
                                im.getchannel("A").getpixel(
                                    (im.width // 2, im.height // 2)
                                ),
                                alpha,
                            )
                self.assertEqual(manifest["width"], size[0])

    def test_glass_transparency(self) -> None:
        glass = Image.new("RGBA", (160, 200), (0, 0, 0, 0))
        brush = ImageDraw.Draw(glass)
        brush.polygon(
            [(20, 40), (140, 40), (120, 180), (40, 180)], fill=(170, 200, 230, 70)
        )
        brush.ellipse((20, 25, 140, 55), outline=(255, 255, 255, 220), width=4)
        data = BytesIO()
        glass.save(data, "PNG")
        info, archive = render(data.getvalue())
        self.assertTrue(info["transparent"])
        with ZipFile(BytesIO(archive)) as files:
            self.assertNotIn("cut-320.webp", files.namelist())
            with Image.open(BytesIO(files.read("full-320.webp"))) as image:
                self.assertEqual(
                    image.getchannel("A").tobytes(), glass.getchannel("A").tobytes()
                )

    def test_edge_and_orientation(self) -> None:
        im = Image.new("RGB", (200, 100), "white")
        ImageDraw.Draw(im).rectangle((0, 10, 60, 90), fill="black")
        exif = Image.Exif()
        exif[274] = 6
        data = BytesIO()
        im.save(data, "JPEG", exif=exif)
        info, archive = render(data.getvalue())
        self.assertEqual((info["width"], info["height"]), (100, 200))
        self.assertNotIn("cut-96.webp", ZipFile(BytesIO(archive)).namelist())


class PhotoTests(test_catalog.CatalogFixture):
    def upload_photo(self, raw: bytes, key: str = "") -> "HttpResponse":
        return self.client.post(
            self.first + "photos/",
            {"photo": SimpleUploadedFile("item.png", raw)},
            HTTP_IDEMPOTENCY_KEY=key or str(uuid4()),
        )

    def test_private_variants(self) -> None:
        key = str(uuid4())
        raw = sample()
        upload = self.upload_photo(raw, key).json()
        self.assertEqual(upload["status"], "queued")
        self.assertEqual(self.upload_photo(raw, key).json(), upload)
        self.assertEqual(self.upload_photo(sample((80, 80)), key).status_code, 409)
        endpoint = "photos/" + upload["id"] + "/"
        self.assertEqual(
            self.client.get(self.first + endpoint + "full-96.webp/").status_code, 404
        )
        self.assertEqual(sweep(), 1)
        self.assertEqual(sweep(), 0)
        self.assertFalse(Photo.objects.exists())
        info = self.client.get(self.first + endpoint).json()
        self.assertEqual(info["status"], "ready")
        self.assertNotIn("original", info)
        self.assertEqual(
            self.client.get(self.first + endpoint + "original/").status_code, 404
        )
        self.assertEqual(self.client.get(self.second + endpoint).status_code, 404)
        url = endpoint + "cut-96.webp/"
        response = self.client.get(self.first + url)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(len(response.content), info["files"]["cut-96.webp"]["bytes"])
        self.assertNotEqual(response.content, raw)
        ref = upload["id"] + ":cut"
        body = dict(
            kind="product",
            category=self.category,
            id=self.product,
            version=1,
            details={**test_catalog.sample(), "image": ref},
        )
        self.assertEqual(self.send(self.first, body).status_code, 200)
        self.assertEqual(
            self.send(self.second, {**self.copy, "version": 2}).status_code, 200
        )
        item = self.client.get(self.second).json()["items"][0]
        image = item["details"]["image"]
        self.assertNotEqual(image, ref)
        self.assertEqual(
            self.client.get(
                self.second + url.replace(upload["id"], image.split(":")[0])
            ).content,
            response.content,
        )
        self.assertEqual(
            self.send(
                self.second, {**body, "id": item["id"], "category": item["category"]}
            ).status_code,
            404,
        )
        self.grant.active = False
        self.grant.save()
        self.assertEqual(self.client.get(self.first + url).status_code, 403)

    def test_lease_recovery_and_revocation_during_render(self) -> None:
        upload = self.upload_photo(sample()).json()

        def revoke(raw: bytes) -> tuple[dict[str, object], bytes]:
            self.grant.active = False
            self.grant.save()
            return render(raw)

        with patch("core.src.modules.catalog.infrastructure.worker.render", revoke):
            self.assertEqual(sweep(), 0)
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            photo = Photo.objects.get(pk=upload["id"])
            self.assertFalse(photo.bundle)
            self.assertEqual(photo.status, "working")
            photo.lease = timezone.now()
            photo.save(update_fields=["lease"])
        self.grant.active = True
        self.grant.save()
        self.assertEqual(sweep(), 1)
        self.assertEqual(sweep(), 0)

    def test_reject_tiff(self) -> None:
        data = BytesIO()
        Image.new("RGB", (100, 100), "white").save(data, "TIFF")
        self.assertEqual(self.upload_photo(data.getvalue()).status_code, 400)
        with self.assertRaises(OSError):
            render(data.getvalue())

    def test_denied_and_failed(self) -> None:
        self.assertEqual(self.upload_photo(b"not image").status_code, 400)
        upload = self.upload_photo(b"\xff\xd8\xffbroken").json()
        self.grant.active = False
        self.grant.save()
        self.assertEqual(sweep(), 0)
        self.grant.active = True
        self.grant.save()
        self.assertEqual(sweep(), 1)
        self.assertEqual(
            self.client.get(self.first + "photos/" + upload["id"] + "/").json()[
                "status"
            ],
            "failed",
        )
