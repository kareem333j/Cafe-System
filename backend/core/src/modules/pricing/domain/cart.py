from collections.abc import Callable


def calculate(
    price: Callable[[object, object, object], int], number: int, data: dict[str, object]
) -> dict[str, object]:
    rows = data.get("lines")
    if (
        set(data) != {"version", "lines"}
        or not isinstance(rows, list)
        or not 1 <= len(rows) <= 50
    ):
        raise ValueError
    totals: list[int] = []
    count = 0
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "id",
            "size",
            "extras",
            "quantity",
        }:
            raise ValueError
        quantity = row["quantity"]
        if type(quantity) is not int or not 1 <= quantity <= 99:
            raise ValueError
        count += quantity
        if count > 1000:
            raise ValueError
        unit = price(row["id"], row["size"], row["extras"])
        totals.append(unit * quantity)
    return dict(
        state="priced", currency="EGP", version=number, lines=totals, total=sum(totals)
    )
