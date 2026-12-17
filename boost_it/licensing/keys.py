"""Licence key format: BIJ1.<payload>.<signature>, both parts base64url.

The payload is compact JSON: name, email, plan, exp (YYYY-MM-DD or null for a
lifetime key), iss (issue date) and a short random id. The signature is
Ed25519 over the exact payload text, so nothing has to be re-serialised to
check it.
"""
import base64
import binascii
import datetime as _dt
import json
import os
from dataclasses import dataclass
from typing import Optional

from boost_it.licensing import ed25519

PREFIX = "BIJ1"


@dataclass
class LicenceInfo:
    name: str
    email: str
    plan: str
    expires: Optional[_dt.date]  # None = never expires
    issued: Optional[_dt.date]
    key_id: str

    def expired_on(self, today: _dt.date) -> bool:
        return self.expires is not None and today > self.expires


class KeyError_(ValueError):
    """Raised when a key is malformed or its signature does not check out."""


def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _date(s):
    return _dt.date.fromisoformat(s) if s else None


def clean_key(text: str) -> str:
    """Drop spaces and line breaks a buyer may paste along with the key."""
    return "".join((text or "").split())


def make_key(secret: bytes, name: str, email: str = "", plan: str = "lifetime",
             expires: Optional[_dt.date] = None, issued: Optional[_dt.date] = None) -> str:
    payload = {
        "name": name.strip(),
        "email": email.strip(),
        "plan": plan.strip() or "lifetime",
        "exp": expires.isoformat() if expires else None,
        "iss": (issued or _dt.date.today()).isoformat(),
        "id": binascii.hexlify(os.urandom(4)).decode(),
    }
    body = _b64e(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    sig = ed25519.sign(secret, body.encode("ascii"))
    return f"{PREFIX}.{body}.{_b64e(sig)}"


def parse_key(key: str, public_key: bytes) -> LicenceInfo:
    """Return the licence details, or raise KeyError_ with a plain reason."""
    key = clean_key(key)
    if not public_key or len(public_key) != 32:
        raise KeyError_("This copy of the app has no licence public key set.")
    parts = key.split(".")
    if len(parts) != 3 or parts[0] != PREFIX:
        raise KeyError_("That doesn't look like a Boost It Junior licence key.")
    body, sig_txt = parts[1], parts[2]
    try:
        sig = _b64d(sig_txt)
        payload = json.loads(_b64d(body).decode("utf-8"))
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise KeyError_("The licence key is damaged. Copy it again in full.")
    if not ed25519.verify(public_key, body.encode("ascii"), sig):
        raise KeyError_("The licence key is not valid.")
    try:
        return LicenceInfo(
            name=str(payload.get("name", "")),
            email=str(payload.get("email", "")),
            plan=str(payload.get("plan", "")),
            expires=_date(payload.get("exp")),
            issued=_date(payload.get("iss")),
            key_id=str(payload.get("id", "")),
        )
    except (TypeError, ValueError):
        raise KeyError_("The licence key is damaged. Copy it again in full.")
