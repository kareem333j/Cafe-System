"""Windows-only process boundary check with synthetic activation credentials."""

import json
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import UUID, uuid4

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

probe = Path(sys.argv[1]).resolve()
token = "CCT1-" + secrets.token_urlsafe(32)
challenge = secrets.token_hex(32)
receipt = str(uuid4())


def verify(line, step, nonce):
    data = json.loads(line)
    assert set(data) == {"token", "attempt", "public", "challenge", "step", "proof"}
    assert data["token"] == token and data["step"] == step and data["challenge"] == nonce
    assert UUID(data["attempt"]).version == 4
    public = data["public"]
    key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), bytes.fromhex(public))
    parts = ["custom-cafe-trial-v1", step, data["attempt"], public, token, nonce]
    key.verify(bytes.fromhex(data["proof"]), "\n".join(parts).encode("ascii"), ec.ECDSA(hashes.SHA256()))
    return data["attempt"], public


with tempfile.TemporaryDirectory() as home:
    def run(*responses, code):
        output = subprocess.run(
            [str(probe), "submit", home],
            input=token + "\n" + "".join(json.dumps(r) + "\n" for r in responses),
            capture_output=True, text=True, timeout=20,
        )
        assert output.returncode == code, output.returncode
        return output.stdout.splitlines()

    initial, = run(code=3)
    attempt, public = verify(initial, "reserve", "")
    try:
        reserved = dict(state="reserved", challenge=challenge)
        active = dict(state="active", receipt=receipt, plan="pro", mode="hybrid")
        first, second = run(reserved, code=3)
        assert verify(first, "reserve", "") == (attempt, public)
        assert verify(second, "confirm", challenge) == (attempt, public)
        first, second, result = run(reserved, active, code=0)
        assert verify(first, "reserve", "") == (attempt, public)
        assert verify(second, "confirm", challenge) == (attempt, public)
        assert result == receipt
        first, result = run(active, code=0)
        assert verify(first, "reserve", "") == (attempt, public)
        assert result == receipt
        record, = Path(home).glob("*.dat")
        assert token.encode() not in record.read_bytes()
        record.write_bytes(b"damaged")
        assert run(code=4) == []
    finally:
        subprocess.run([str(probe), "cleanup", attempt], input="", text=True, check=True, timeout=20)
