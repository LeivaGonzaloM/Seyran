"""Encrypted local backup export/import for SEYRAN_HOME.

Uses PBKDF2-HMAC-SHA256 key derivation + HMAC-SHA256 authenticated encryption
implemented purely with the Python standard library (no extra binary deps).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import os
import secrets
import tarfile
from pathlib import Path

from seyran.paths import ensure_secure_dir

_FORMAT_MAGIC = "seyran-backup-v1"
_PBKDF2_ITERS = 200_000
_INCLUDE_ITEMS = (
    "identity.toml",
    "channels.toml",
    "runtime.toml",
    "connectors.toml",
    "browser.toml",
    "skills.toml",
    "history",
    "memory",
)


def _derive_keys(password: str, salt: bytes) -> tuple[bytes, bytes]:
    material = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _PBKDF2_ITERS, dklen=64
    )
    return material[:32], material[32:]


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    chunks: list[bytes] = []
    produced = 0
    counter = 0
    while produced < length:
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(8, "big")).digest()
        chunks.append(block)
        produced += len(block)
        counter += 1
    return b"".join(chunks)[:length]


def _xor_bytes(data: bytes, stream: bytes) -> bytes:
    return bytes(a ^ b for a, b in zip(data, stream, strict=True))


def export_backup(home: Path, output_file: Path, password: str) -> Path:
    """Bundle and encrypt non-weight SEYRAN_HOME state into a portable file."""
    if len(password) < 8:
        raise ValueError("La contraseña de respaldo debe tener al menos 8 caracteres.")
    if not home.is_dir():
        raise FileNotFoundError(f"No existe el directorio {home}.")

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name in _INCLUDE_ITEMS:
            candidate = home / name
            if candidate.exists():
                tar.add(candidate, arcname=name)
    plaintext = buf.getvalue()

    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    enc_key, mac_key = _derive_keys(password, salt)
    ciphertext = _xor_bytes(plaintext, _keystream(enc_key, nonce, len(plaintext)))
    tag = hmac.new(mac_key, salt + nonce + ciphertext, hashlib.sha256).digest()

    envelope = {
        "format": _FORMAT_MAGIC,
        "iterations": _PBKDF2_ITERS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "tag": base64.b64encode(tag).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
    }
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(envelope), encoding="utf-8")
    if os.name == "posix":
        try:
            os.chmod(output_file, 0o600)
        except OSError:
            pass
    return output_file


def import_backup(input_file: Path, target_home: Path, password: str) -> list[str]:
    """Authenticate, decrypt, and safely extract a Seyran backup archive."""
    envelope = json.loads(input_file.read_text(encoding="utf-8"))
    if envelope.get("format") != _FORMAT_MAGIC:
        raise ValueError("Formato de respaldo no reconocido.")
    salt = base64.b64decode(envelope["salt"])
    nonce = base64.b64decode(envelope["nonce"])
    expected_tag = base64.b64decode(envelope["tag"])
    ciphertext = base64.b64decode(envelope["ciphertext"])

    enc_key, mac_key = _derive_keys(password, salt)
    actual_tag = hmac.new(mac_key, salt + nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(actual_tag, expected_tag):
        raise ValueError("Contraseña incorrecta o archivo de respaldo alterado.")

    plaintext = _xor_bytes(ciphertext, _keystream(enc_key, nonce, len(ciphertext)))
    ensure_secure_dir(target_home)
    extracted: list[str] = []
    with tarfile.open(fileobj=io.BytesIO(plaintext), mode="r:gz") as tar:
        resolved_root = target_home.resolve()
        for member in tar.getmembers():
            dest = (resolved_root / member.name).resolve()
            if resolved_root not in dest.parents and dest != resolved_root:
                raise ValueError(f"Ruta insegura en respaldo: {member.name}")
            if member.issym() or member.islnk():
                raise ValueError(f"Enlaces simbólicos no permitidos en respaldo: {member.name}")
            tar.extract(member, path=resolved_root, filter="data")
            extracted.append(member.name)
    return extracted


__all__ = ["export_backup", "import_backup"]
