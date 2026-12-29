"""Optional local profile login and avatar storage under SEYRAN_HOME."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from pathlib import Path

from pydantic import BaseModel

from seyran.config import read_toml, write_secure_toml
from seyran.paths import ensure_secure_dir, get_auth_path, get_avatars_dir

_PBKDF2_ITERS = 200_000
_ALLOWED_AVATAR_ROLES = {"agent", "user"}
_ALLOWED_IMAGE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
_EXT_TO_MIME = {ext: mime for mime, ext in _ALLOWED_IMAGE_TYPES.items()}
_MAX_AVATAR_BYTES = 5 * 1024 * 1024  # 5 MB


class ProfileAuthConfig(BaseModel):
    """Optional login configuration stored outside the repo (0600)."""

    enabled: bool = False
    username: str = ""
    password_salt: str = ""
    password_hash: str = ""


def _hash_password(password: str, salt: bytes) -> str:
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERS, dklen=32)
    return base64.b64encode(digest).decode("ascii")


def load_auth_config(home: Path | None = None) -> ProfileAuthConfig:
    data = read_toml(get_auth_path(home))
    if not data:
        return ProfileAuthConfig()
    return ProfileAuthConfig.model_validate(data)


def set_profile_login(
    username: str,
    password: str,
    *,
    home: Path | None = None,
) -> ProfileAuthConfig:
    """Enable optional local profile login using PBKDF2-HMAC-SHA256."""
    clean_user = username.strip()
    if not clean_user:
        raise ValueError("El nombre de usuario no puede estar vacío.")
    if len(password) < 4:
        raise ValueError("La contraseña debe tener al menos 4 caracteres.")
    salt = secrets.token_bytes(16)
    cfg = ProfileAuthConfig(
        enabled=True,
        username=clean_user,
        password_salt=base64.b64encode(salt).decode("ascii"),
        password_hash=_hash_password(password, salt),
    )
    write_secure_toml(get_auth_path(home), cfg.model_dump())
    return cfg


def disable_profile_login(*, home: Path | None = None) -> ProfileAuthConfig:
    cfg = ProfileAuthConfig(enabled=False, username="", password_salt="", password_hash="")
    write_secure_toml(get_auth_path(home), cfg.model_dump())
    return cfg


def verify_profile_login(
    username: str,
    password: str,
    *,
    home: Path | None = None,
) -> bool:
    cfg = load_auth_config(home)
    if not cfg.enabled:
        return True
    if not hmac.compare_digest(username.strip(), cfg.username):
        return False
    try:
        salt = base64.b64decode(cfg.password_salt)
    except Exception:
        return False
    expected = cfg.password_hash
    actual = _hash_password(password, salt)
    return hmac.compare_digest(actual, expected)


def _validate_role(role: str) -> str:
    norm = role.strip().lower()
    if norm not in _ALLOWED_AVATAR_ROLES:
        raise ValueError(f"Rol de avatar inválido: '{role}'. Usa 'agent' o 'user'.")
    return norm


def find_avatar(role: str, *, home: Path | None = None) -> tuple[Path, str] | None:
    """Locate saved avatar file and its MIME type if present."""
    clean_role = _validate_role(role)
    avatar_dir = get_avatars_dir(home)
    if not avatar_dir.is_dir():
        return None
    for ext, mime in _EXT_TO_MIME.items():
        candidate = avatar_dir / f"{clean_role}{ext}"
        if candidate.is_file():
            return candidate, mime
    return None


def save_avatar(
    role: str,
    data: bytes,
    content_type: str,
    *,
    home: Path | None = None,
) -> Path:
    """Validate and save an avatar image under SEYRAN_HOME/avatars/."""
    clean_role = _validate_role(role)
    mime = content_type.split(";", 1)[0].strip().lower()
    if mime not in _ALLOWED_IMAGE_TYPES:
        raise ValueError("Formato de imagen no soportado. Usa PNG, JPG, WEBP o GIF.")
    if not data:
        raise ValueError("El archivo de imagen está vacío.")
    if len(data) > _MAX_AVATAR_BYTES:
        raise ValueError("La imagen supera el límite máximo de 5 MB.")

    avatar_dir = ensure_secure_dir(get_avatars_dir(home))
    # Remove any previous avatar extension for this role.
    for old_ext in _EXT_TO_MIME:
        old = avatar_dir / f"{clean_role}{old_ext}"
        if old.is_file():
            old.unlink()

    ext = _ALLOWED_IMAGE_TYPES[mime]
    target = avatar_dir / f"{clean_role}{ext}"
    target.write_bytes(data)
    if os.name == "posix":
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
    return target


def delete_avatar(role: str, *, home: Path | None = None) -> bool:
    found = find_avatar(role, home=home)
    if not found:
        return False
    found[0].unlink()
    return True


__all__ = [
    "ProfileAuthConfig",
    "delete_avatar",
    "disable_profile_login",
    "find_avatar",
    "load_auth_config",
    "save_avatar",
    "set_profile_login",
    "verify_profile_login",
]
