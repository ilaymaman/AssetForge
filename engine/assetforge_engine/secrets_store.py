"""Local secret storage for API keys.

Windows: encrypted with DPAPI (CryptProtectData, current-user scope) — only this Windows user can decrypt.
Other platforms: refused unless ASSETFORGE_ALLOW_PLAINTEXT_SECRETS=1 (documented limitation).
Secrets are never returned by the API, never logged, and never placed in AI prompts.
"""
from __future__ import annotations

import base64
import ctypes
import os
import sys

from .db import Database

_PREFIX = "secret:"


class SecretStoreError(RuntimeError):
    pass


if sys.platform == "win32":
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32
    _ENTROPY = b"AssetForge.v1"

    def _blob(data: bytes) -> _Blob:
        buf = ctypes.create_string_buffer(data, len(data))
        return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))

    def _protect(plain: bytes) -> bytes:
        out = _Blob()
        ent = _blob(_ENTROPY)
        if not _crypt32.CryptProtectData(ctypes.byref(_blob(plain)), "AssetForge", ctypes.byref(ent), None, None, 0x1, ctypes.byref(out)):
            raise SecretStoreError("Windows DPAPI encryption failed.")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            _kernel32.LocalFree(out.pbData)

    def _unprotect(enc: bytes) -> bytes:
        out = _Blob()
        ent = _blob(_ENTROPY)
        if not _crypt32.CryptUnprotectData(ctypes.byref(_blob(enc)), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(out)):
            raise SecretStoreError("Windows DPAPI decryption failed (was the key saved by another Windows user?).")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            _kernel32.LocalFree(out.pbData)
else:  # pragma: no cover - non-Windows
    def _protect(plain: bytes) -> bytes:
        if os.environ.get("ASSETFORGE_ALLOW_PLAINTEXT_SECRETS") != "1":
            raise SecretStoreError("Secure secret storage is only implemented on Windows (DPAPI).")
        return plain

    def _unprotect(enc: bytes) -> bytes:
        return enc


def set_secret(db: Database, name: str, value: str | None) -> None:
    if not value:
        db.execute("DELETE FROM settings WHERE key = ?", (_PREFIX + name,))
        return
    db.set_setting(_PREFIX + name, base64.b64encode(_protect(value.encode("utf-8"))).decode("ascii"))


def get_secret(db: Database, name: str) -> str | None:
    raw = db.get_setting(_PREFIX + name)
    if not raw:
        return None
    return _unprotect(base64.b64decode(raw)).decode("utf-8")


def has_secret(db: Database, name: str) -> bool:
    return db.get_setting(_PREFIX + name) is not None
