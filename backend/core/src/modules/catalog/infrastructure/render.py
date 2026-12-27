from io import BytesIO
from zipfile import ZipFile

from PIL import Image, ImageChops, ImageDraw, ImageOps

SIZES = {96: 6, 160: 12, 320: 25, 480: 45, 720: 75}
FORMATS = ("JPEG", "PNG", "WEBP")


def isolate(image: Image.Image) -> Image.Image | None:
    # Only remove a nearly uniform region connected to an unbroken border.
    if image.getchannel("A").getextrema() != (255, 255):
        return None
    rgb = image.convert("RGB")
    delta = ImageChops.difference(rgb, Image.new("RGB", rgb.size, rgb.getpixel((0, 0))))
    r, g, b = delta.split()
    mask = ImageChops.lighter(r, ImageChops.lighter(g, b)).point(
        lambda n: 255 if n > 6 else 0
    )
    box = mask.getbbox()
    if not box or min(box[0], box[1], rgb.width - box[2], rgb.height - box[3]) < 3:
        return None
    if mask.histogram()[255] < rgb.width * rgb.height // 25:
        return None
    ImageDraw.floodfill(mask, (0, 0), 128)
    result = image.copy()
    result.putalpha(mask.point(lambda n: 0 if n == 128 else 255))
    return result


def render(raw: bytes) -> tuple[dict[str, object], bytes]:
    with Image.open(BytesIO(raw), formats=FORMATS) as src:
        if (
            src.width * src.height > 16_000_000
            or max(src.size) > 8192
            or min(src.size) < 64
            or getattr(src, "is_animated", False)
        ):
            raise ValueError
        image = ImageOps.exif_transpose(src).convert("RGBA")
    image.info.clear()
    width, height = image.size
    image.thumbnail((720, 720), Image.Resampling.LANCZOS)
    if not image.getbbox():
        raise ValueError
    modes = {"full": image}
    cut = isolate(image)
    if cut is not None:
        modes["cut"] = cut
    output = BytesIO()
    files: dict[str, object] = {}
    with ZipFile(output, "w") as archive:
        for mode, picture in modes.items():
            for size, limit in SIZES.items():
                thumb = picture.copy()
                thumb.thumbnail((size, size), Image.Resampling.LANCZOS)
                for fmt in ("webp", "jpeg"):
                    view = thumb
                    if fmt == "jpeg":
                        view = Image.new("RGB", thumb.size, "#fff7e6")
                        view.paste(thumb, mask=thumb.getchannel("A"))
                    stream = BytesIO()
                    view.save(stream, format=fmt, quality=86)
                    key = f"{mode}-{size}.{fmt}"
                    payload = stream.getvalue()
                    archive.writestr(key, payload)
                    files[key] = dict(
                        width=view.width,
                        height=view.height,
                        bytes=len(payload),
                        over=len(payload) > limit * 1024,
                    )
    return dict(
        width=width,
        height=height,
        files=files,
        transparent=image.getchannel("A").getextrema() != (255, 255),
    ), output.getvalue()
