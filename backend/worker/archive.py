"""Versioned, authenticated, bounded frames. No pickle, SQL, or extracted paths."""

import json
import os
import zlib
from collections.abc import Iterable, Iterator
from hashlib import sha256
from typing import BinaryIO
from uuid import UUID

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

MAGIC = b"CCBK\x01"
MAX_FRAME = 96 * 1024 * 1024
type Record = list[object]


def cipher(header: bytes, master: str | None = None) -> AESGCM:
    if master is None:
        master = settings.CAFE_BACKUP_KEY
    if not isinstance(master, str) or len(master) < 32:
        raise ValueError("Recovery key not configured")
    key = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=header, info=b"custom-cafe/backup/v1"
    ).derive(master.encode())
    return AESGCM(key)


def encode(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        allow_nan=False,
    ).encode()


def write_archive(
    out: BinaryIO, tenant: UUID, rows: Iterable[Record], *, master: str | None = None
) -> str:
    header = MAGIC + tenant.bytes + os.urandom(16)
    aes = cipher(header, master)
    out.write(header)
    digest = sha256()
    count = 0
    batch = bytearray()

    def send(block: bytes, final: bool = False) -> None:
        nonlocal count
        if len(block) > MAX_FRAME:
            raise ValueError("Record too large")
        flag = b"F" if final else b"D"
        nonce = count.to_bytes(12, "big")
        payload = aes.encrypt(nonce, zlib.compress(block, 1), header + flag)
        if len(payload) > MAX_FRAME:
            raise ValueError("Frame too large")
        out.write(flag + len(payload).to_bytes(4, "big") + payload)
        count += 1

    for row in rows:
        line = encode(row) + b"\n"
        digest.update(line)
        batch.extend(line)
        if len(batch) >= 512 * 1024:
            send(bytes(batch))
            batch.clear()
    if batch:
        send(bytes(batch))
    send(digest.digest(), True)
    return digest.hexdigest()


def read_archive(
    src: BinaryIO, tenant: UUID, *, master: str | None = None
) -> Iterator[Record]:
    header = src.read(len(MAGIC) + 32)
    if len(header) != len(MAGIC) + 32 or not header.startswith(MAGIC + tenant.bytes):
        raise ValueError("Unknown format or different cafe")
    aes = cipher(header, master)
    digest = sha256()
    count = 0
    while True:
        flag = src.read(1)
        size = int.from_bytes(src.read(4), "big")
        if flag not in (b"D", b"F") or not 16 <= size <= MAX_FRAME:
            raise ValueError("Invalid frame")
        compressed = aes.decrypt(
            count.to_bytes(12, "big"), src.read(size), header + flag
        )
        stream = zlib.decompressobj()
        block = stream.decompress(compressed, MAX_FRAME + 1)
        if len(block) > MAX_FRAME or not stream.eof or stream.unused_data:
            raise ValueError("Oversized frame")
        if flag == b"F":
            if block != digest.digest() or src.read(1):
                raise ValueError("Incomplete archive")
            return
        digest.update(block)
        for line in block.splitlines():
            row = json.loads(line)
            if not isinstance(row, list) or len(row) != 3:
                raise ValueError("Bad record")
            yield row
        count += 1
