from __future__ import annotations

SECTIONS: tuple[str, ...] = (
    "logo",
    "brand",
    "info",
    "extra_top",
    "status",
    "meta",
    "items",
    "totals",
    "extra_bottom",
    "footer",
)

DEFAULT_RECEIPT: dict[str, object] = {
    "paper": "80",
    "fontSize": "md",
    "lineSpacing": "normal",
    "density": "normal",
    "divider": "dashed",
    "borderStyle": "none",
    "align": "center",
    "showLogo": True,
    "logoWidth": 65,
    "logoAlign": "center",
    "logoMono": True,
    "showBrand": True,
    "brandText": "",
    "brandSize": "lg",
    "brandBold": True,
    "showBranch": True,
    "subtitle": "",
    "address": "",
    "phone": "",
    "taxNumber": "",
    "crNumber": "",
    "showStatus": True,
    "statusStyle": "box",
    "draftLabel": "مسودة قبل المراجعة والتأكيد — لا تُعدّ فاتورة نهائية",
    "unpaidLabel": "إيصال طلب — غير مدفوع",
    "paidLabel": "فاتورة مدفوعة",
    "showOrderRef": True,
    "showDate": True,
    "showCustomer": True,
    "showPhone": False,
    "itemsStyle": "rows",
    "showUnitPrice": False,
    "showExtras": True,
    "showNotes": True,
    "itemBold": False,
    "showSubtotal": True,
    "showDiscount": True,
    "showService": True,
    "showTax": True,
    "showZeroRows": True,
    "totalStyle": "line",
    "currencyLabel": "ج.م",
    "extraHeaderBlocks": [],
    "extraFooterBlocks": [],
    "footerText": "شكرًا لزيارتكم · نتمنى لكم يومًا سعيدًا",
    "showQrHint": False,
    "qrHintText": "تابعونا على مواقع التواصل الاجتماعي",
    "showCutMark": False,
    "order": list(SECTIONS),
}


def _clean_text(value: object, limit: int) -> str:
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError
    cleaned = "".join(ch for ch in value if ch.isprintable() or ch == "\n").strip()
    if len(cleaned) > limit:
        raise ValueError
    return cleaned


def _choice(value: object, allowed: tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError
    return value


def _flag(value: object) -> bool:
    if not isinstance(value, bool):
        raise ValueError
    return value


def _blocks(value: object, limit: int) -> list[dict[str, object]]:
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError
    result: list[dict[str, object]] = []
    seen: set[str] = set()
    for row in value:
        if not isinstance(row, dict) or set(row) != {
            "id",
            "text",
            "align",
            "bold",
            "size",
        }:
            raise ValueError
        bid = _clean_text(row["id"], 40)
        if not bid or bid in seen:
            raise ValueError
        seen.add(bid)
        result.append(
            {
                "id": bid,
                "text": _clean_text(row["text"], 200),
                "align": _choice(row["align"], ("center", "right", "left")),
                "bold": _flag(row["bold"]),
                "size": _choice(row["size"], ("sm", "md", "lg")),
            }
        )
    return result


def validate_receipt(raw: object) -> dict[str, object]:
    if not isinstance(raw, dict):
        raise ValueError
    if set(raw) != set(DEFAULT_RECEIPT):
        raise ValueError
    logo_width = raw["logoWidth"]
    if type(logo_width) is not int or not 25 <= logo_width <= 100:
        raise ValueError
    order = raw["order"]
    if (
        not isinstance(order, list)
        or len(order) != len(SECTIONS)
        or any(not isinstance(s, str) for s in order)
        or set(order) != set(SECTIONS)
    ):
        raise ValueError
    return {
        "paper": _choice(raw["paper"], ("80", "58")),
        "fontSize": _choice(raw["fontSize"], ("sm", "md", "lg")),
        "lineSpacing": _choice(raw["lineSpacing"], ("tight", "normal", "airy")),
        "density": _choice(raw["density"], ("compact", "normal", "spacious")),
        "divider": _choice(raw["divider"], ("dashed", "solid", "dotted", "none")),
        "borderStyle": _choice(raw["borderStyle"], ("none", "frame", "top_bottom")),
        "align": _choice(raw["align"], ("center", "right")),
        "showLogo": _flag(raw["showLogo"]),
        "logoWidth": logo_width,
        "logoAlign": _choice(raw["logoAlign"], ("center", "right", "left")),
        "logoMono": _flag(raw["logoMono"]),
        "showBrand": _flag(raw["showBrand"]),
        "brandText": _clean_text(raw["brandText"], 80),
        "brandSize": _choice(raw["brandSize"], ("md", "lg", "xl")),
        "brandBold": _flag(raw["brandBold"]),
        "showBranch": _flag(raw["showBranch"]),
        "subtitle": _clean_text(raw["subtitle"], 120),
        "address": _clean_text(raw["address"], 200),
        "phone": _clean_text(raw["phone"], 40),
        "taxNumber": _clean_text(raw["taxNumber"], 40),
        "crNumber": _clean_text(raw["crNumber"], 40),
        "showStatus": _flag(raw["showStatus"]),
        "statusStyle": _choice(raw["statusStyle"], ("box", "solid", "text")),
        "draftLabel": _clean_text(raw["draftLabel"], 100),
        "unpaidLabel": _clean_text(raw["unpaidLabel"], 100),
        "paidLabel": _clean_text(raw["paidLabel"], 100),
        "showOrderRef": _flag(raw["showOrderRef"]),
        "showDate": _flag(raw["showDate"]),
        "showCustomer": _flag(raw["showCustomer"]),
        "showPhone": _flag(raw["showPhone"]),
        "itemsStyle": _choice(raw["itemsStyle"], ("rows", "table")),
        "showUnitPrice": _flag(raw["showUnitPrice"]),
        "showExtras": _flag(raw["showExtras"]),
        "showNotes": _flag(raw["showNotes"]),
        "itemBold": _flag(raw["itemBold"]),
        "showSubtotal": _flag(raw["showSubtotal"]),
        "showDiscount": _flag(raw["showDiscount"]),
        "showService": _flag(raw["showService"]),
        "showTax": _flag(raw["showTax"]),
        "showZeroRows": _flag(raw["showZeroRows"]),
        "totalStyle": _choice(raw["totalStyle"], ("line", "box", "inverted")),
        "currencyLabel": _clean_text(raw["currencyLabel"], 12) or "ج.م",
        "extraHeaderBlocks": _blocks(raw["extraHeaderBlocks"], 4),
        "extraFooterBlocks": _blocks(raw["extraFooterBlocks"], 6),
        "footerText": _clean_text(raw["footerText"], 220),
        "showQrHint": _flag(raw["showQrHint"]),
        "qrHintText": _clean_text(raw["qrHintText"], 120),
        "showCutMark": _flag(raw["showCutMark"]),
        "order": [str(s) for s in order],
    }


def merge_receipt(stored: object, branch_address: str = "") -> dict[str, object]:
    merged: dict[str, object] = {
        **DEFAULT_RECEIPT,
        "order": list(SECTIONS),
        "extraHeaderBlocks": [],
        "extraFooterBlocks": [],
    }
    if branch_address:
        merged["address"] = branch_address
    if isinstance(stored, dict) and stored:
        try:
            merged = validate_receipt({**merged, **stored})
        except ValueError:
            for k in DEFAULT_RECEIPT:
                if k in stored:
                    candidate = {**merged, k: stored[k]}
                    try:
                        merged = validate_receipt(candidate)
                    except ValueError:
                        continue
    return merged
