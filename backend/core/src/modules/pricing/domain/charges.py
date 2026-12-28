def charges(subtotal: object, policy: dict[str, object]) -> dict[str, int]:
    if type(subtotal) is not int or subtotal < 0:
        raise ValueError

    def part(base: int, field: str) -> int:
        whole, _, fraction = str(policy[field]).partition(".")
        points = int(whole) * 100 + int(fraction.ljust(2, "0"))
        if not 0 <= points <= 10000:
            raise ValueError
        return (base * points + 5000) // 10000

    discount = part(subtotal, "discount")
    net = subtotal - discount
    service = part(net, "service")
    tax = part(net + service if policy["tax_service"] else net, "tax")
    total = net + service + tax
    if total > 9007199254740991:
        raise ValueError
    return dict(
        subtotal=subtotal, discount=discount, service=service, tax=tax, total=total
    )
