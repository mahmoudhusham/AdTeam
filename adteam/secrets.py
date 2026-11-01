"""Cloud keys typed into Settings (§9.2.1, §9.2.10).

Stored in ``<appdata>/secrets.json``, encrypted with Windows DPAPI (per Windows user, no extra
dependency) so they are not plain text on disk. Elsewhere they are stored base64-only. The API
never returns a key, only whether it is set. ``apply_to_env()`` puts them into the process
environment, where the providers (LangChain, fal) look for them; a real environment variable wins.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
from pathlib import Path

# name -> (what it unlocks, where to get it)
KEYS: dict[str, str] = {
    "FAL_KEY": "fal.ai: cloud images and video clips for the final version",
    "ANTHROPIC_API_KEY": "Anthropic Claude: a cloud AI model for the team",
    "OPENAI_API_KEY": "OpenAI or a compatible service: a cloud AI model and the cloud voice",
}


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    if sys.platform != "win32":
        return data
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32  # type: ignore[attr-defined]
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = _Blob(len(data), buf), _Blob()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out)):  # UI_FORBIDDEN
        raise OSError("Windows could not protect the key.")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def _file(app_data_dir: Path) -> Path:
    return app_data_dir / "secrets.json"


def _load(app_data_dir: Path) -> dict[str, str]:
    f = _file(app_data_dir)
    if not f.exists():
        return {}
    try:
        raw = json.loads(f.read_text(encoding="utf-8"))
        return {k: _dpapi(base64.b64decode(v), False).decode("utf-8") for k, v in raw.items()
                if k in KEYS}
    except (OSError, ValueError):
        return {}  # unreadable (e.g. copied from another Windows user): ask for the key again


def set_key(app_data_dir: Path, name: str, value: str) -> None:
    if name not in KEYS:
        raise KeyError(name)
    cur = _load(app_data_dir)
    if value.strip():
        cur[name] = value.strip()
    else:
        cur.pop(name, None)
        os.environ.pop(name, None)
    enc = {k: base64.b64encode(_dpapi(v.encode("utf-8"), True)).decode() for k, v in cur.items()}
    f = _file(app_data_dir)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(enc, indent=2), encoding="utf-8")
    apply_to_env(app_data_dir)


_from_store: set[str] = set()


def apply_to_env(app_data_dir: Path) -> None:
    saved = _load(app_data_dir)
    for k in [k for k in _from_store if k not in saved]:  # cleared in Settings
        os.environ.pop(k, None)
        _from_store.discard(k)
    for k, v in saved.items():
        if k not in os.environ or k in _from_store:
            os.environ[k] = v
            _from_store.add(k)


def status(app_data_dir: Path) -> dict[str, dict]:
    saved = _load(app_data_dir)
    return {k: {"set": bool(saved.get(k) or os.environ.get(k)), "saved": k in saved, "what": what}
            for k, what in KEYS.items()}
