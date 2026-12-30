import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, repr=False)
class Proof:
    attempt: UUID
    public: str
    challenge: str
    signature: bytes
    message: bytes
    token: str

    def permitted(
        self,
        device: str,
        attempt: UUID | None,
        challenge: str,
        expires: datetime | None,
        active: bool,
        now: datetime,
    ) -> bool:
        if attempt is None:
            return not self.challenge
        return (
            self.public == device
            and self.attempt == attempt
            and (not self.challenge or self.challenge == challenge)
            and (active or (expires is not None and now < expires))
        )


def parse(data: Mapping[str, object]) -> Proof:
    if set(data) != {"step", "token", "attempt", "public", "challenge", "proof"}:
        raise ValueError

    def field(key: str, pattern: str) -> str:
        value = data[key]
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise ValueError
        return value

    token = field("token", r"CCT1-[A-Za-z0-9_-]{43}")
    attempt = UUID(field("attempt", r"[0-9a-f-]{36}"))
    if attempt.version != 4 or str(attempt) != data["attempt"]:
        raise ValueError
    public = field("public", r"04[0-9a-f]{128}")
    step = field("step", "reserve|confirm")
    challenge = field("challenge", "" if step == "reserve" else "[0-9a-f]{64}")
    signature = bytes.fromhex(field("proof", "[0-9a-f]{16,144}"))
    message = "\n".join(
        ["custom-cafe-trial-v1", step, str(attempt), public, token, challenge]
    ).encode("ascii")
    return Proof(attempt, public, challenge, signature, message, token)
