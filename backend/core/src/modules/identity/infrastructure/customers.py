import json
from datetime import timedelta
from secrets import compare_digest
from uuid import UUID

from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone
from django.utils.crypto import salted_hmac

from ..domain.customer import digits, normalize, password
from ..models import Challenge, Customer, CustomerAction
from .limits import customer_attempt


class Unconfigured(Exception):
    pass


def secret(kind: str, value: str) -> str:
    return salted_hmac("customer." + kind, value, algorithm="sha256").hexdigest()


def lookup(tenant: UUID, phone: str) -> str:
    key = settings.CUSTOMER_INDEX_KEY
    if len(key) < 32 or key in (settings.SECRET_KEY, settings.CUSTOMER_PHONE_KEY):
        raise Unconfigured
    return salted_hmac(
        "customer." + tenant.hex, phone, secret=key, algorithm="sha256"
    ).hexdigest()


def current(tenant: UUID, session: object) -> bool:
    if (
        not isinstance(session, dict)
        or session.get("tenant") != str(tenant)
        or session["expires"] <= timezone.now().timestamp()
    ):
        return False
    return Customer.objects.filter(
        tenant_id=tenant, pk=session["id"], active=True
    ).exists()


def challenge(tenant: UUID, device: str) -> Challenge | None:
    return (
        Challenge.objects.select_for_update()
        .filter(
            tenant_id=tenant,
            device=device,
            consumed=False,
            attempts__lt=5,
            expires__gt=timezone.now(),
        )
        .first()
    )


def signup(tenant: UUID, device: str, phone: str, index: str, raw: str) -> str:
    # Only the local preview explicitly configures this synthetic recipient.
    pin = settings.CUSTOMER_PREVIEW_CODE
    if (
        not settings.CUSTOMER_PREVIEW_PHONE
        or not pin.isascii()
        or not pin.isdecimal()
        or len(pin) != 6
    ):
        raise Unconfigured
    try:
        cipher = Fernet(settings.CUSTOMER_PHONE_KEY)
    except ValueError as exc:
        raise Unconfigured from exc
    encoded = make_password(raw)
    if phone != settings.CUSTOMER_PREVIEW_PHONE:
        return "preview_only"
    row, _ = Challenge.objects.select_for_update().get_or_create(
        tenant_id=tenant,
        device=device,
        defaults=dict(
            lookup=index,
            encrypted_phone=cipher.encrypt(phone.encode()),
            password=encoded,
            expires=timezone.now() + timedelta(minutes=5),
        ),
    )
    if row.lookup != index or row.consumed or row.expires <= timezone.now():
        row.attempts = 0
    row.lookup = index
    row.encrypted_phone = cipher.encrypt(phone.encode())
    row.password = encoded
    row.proof = secret("otp", row.pk.hex + pin)
    row.expires = timezone.now() + timedelta(minutes=5)
    row.consumed = False
    row.save()
    return "verify"


def verify(tenant: UUID, device: str, code: object) -> Customer | None:
    row = challenge(tenant, device)
    if not row:
        return None
    row.attempts += 1
    pin = digits(code)
    valid = (
        len(pin) == 6
        and pin.isascii()
        and pin.isdecimal()
        and compare_digest(row.proof, secret("otp", row.pk.hex + pin))
    )
    row.consumed = valid or row.attempts >= 5
    account = None
    if valid:
        customer, created = Customer.objects.get_or_create(
            tenant_id=tenant,
            lookup=row.lookup,
            defaults=dict(encrypted_phone=row.encrypted_phone, password=row.password),
        )
        if created:
            account = customer
    if row.consumed:
        row.password = ""
        row.encrypted_phone = b""
        row.proof = ""
    row.save()
    return account


def perform(
    tenant: UUID, device: str, address: str, key: UUID, data: dict[str, object]
) -> tuple[str, Customer | None]:
    action = data["action"]
    if action not in ("login", "register", "verify", "logout"):
        raise ValueError
    index = device
    if action in ("login", "register"):
        if set(data) != {"action", "phone", "password"} and not (
            action == "register"
            and set(data) == {"action", "phone", "password", "name"}
        ):
            raise ValueError
        phone = normalize(data["phone"])
        raw = password(data["password"])
        index = lookup(tenant, phone)
    elif set(data) != ({"action", "code"} if action == "verify" else {"action"}):
        raise ValueError
    receipt = secret("receipt", device + json.dumps(data, sort_keys=True))
    previous = CustomerAction.objects.filter(tenant_id=tenant, request_id=key).first()
    if previous:
        if previous.device != receipt or previous.action != action:
            return "stale", None
        return previous.result, None
    if action != "logout" and not customer_attempt(tenant.hex, device, address, index):
        return "limited", None
    account = None
    if action == "register":
        if "name" in data:
            name = data["name"]
            if (
                not isinstance(name, str)
                or not name.isprintable()
                or not 1 <= len(name.strip()) <= 100
            ):
                raise ValueError
            try:
                cipher = Fernet(settings.CUSTOMER_PHONE_KEY)
            except ValueError as exc:
                raise Unconfigured from exc
            customer, created = Customer.objects.get_or_create(
                tenant_id=tenant,
                lookup=index,
                defaults={
                    "name": name.strip(),
                    "encrypted_phone": cipher.encrypt(phone.encode()),
                    "password": make_password(raw),
                },
            )
            account = customer if created else None
            result = "ok" if created else "exists"
        else:
            result = signup(tenant, device, phone, index, raw)
    elif action == "verify":
        account = verify(tenant, device, data["code"])
        result = "ok" if account else "invalid_code"
    elif action == "login":
        candidate = Customer.objects.filter(
            tenant_id=tenant, lookup=index, active=True
        ).first()
        if candidate:
            if check_password(raw, candidate.password):
                account = candidate
        else:
            make_password(raw)
        result = "ok" if account else "denied"
    else:
        result = "logout"
    CustomerAction.objects.create(
        tenant_id=tenant,
        device=receipt,
        request_id=key,
        action=str(action),
        result=result,
    )
    return result, account
