"""Trial clock and licence state.

State lives in %LOCALAPPDATA%\\BoostItJunior\\licence.json. The first-launch
date is also copied to HKCU\\Software\\BoostItJunior on Windows, and the
earliest date found wins, so deleting the JSON file alone does not restart the
trial. A "last seen" date guards against winding the PC clock back.
This is a deterrent, not copy protection: an offline check can be bypassed.
"""
import datetime as _dt
import json
import os
import sys
from dataclasses import dataclass
from typing import Callable, Optional

from boost_it.licensing.keys import KeyError_, LicenceInfo, clean_key, parse_key
from boost_it.licensing.public_key import PUBLIC_KEY_HEX

TRIAL_DAYS = 7
STATE_FILE = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                          "BoostItJunior", "licence.json")

LICENSED = "licensed"
TRIAL = "trial"
TRIAL_ENDED = "trial_ended"
LICENCE_ENDED = "licence_ended"


@dataclass
class LicenceStatus:
    state: str
    days_left: int = 0
    licence: Optional[LicenceInfo] = None

    @property
    def can_use_app(self) -> bool:
        return self.state in (LICENSED, TRIAL)

    def describe(self) -> str:
        if self.state == LICENSED:
            who = self.licence.name or self.licence.email or "you"
            until = (f" until {self.licence.expires:%d %b %Y}" if self.licence.expires
                     else " (no end date)")
            return f"Licensed to {who}{until}."
        if self.state == TRIAL:
            day_word = "day" if self.days_left == 1 else "days"
            return f"Free trial: {self.days_left} {day_word} left."
        if self.state == LICENCE_ENDED:
            return (f"Your licence ended on {self.licence.expires:%d %b %Y}. "
                    f"Enter a new key to keep using the app.")
        return "Your 7-day free trial has ended. Enter a licence key to keep using the app."


class _WinRegistry:
    """First-launch backup copy in HKCU. Does nothing off Windows."""
    PATH = r"Software\BoostItJunior"
    NAME = "InstallStamp"

    def read(self) -> Optional[str]:
        if sys.platform != "win32":
            return None
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.PATH) as k:
                return str(winreg.QueryValueEx(k, self.NAME)[0])
        except Exception:
            return None

    def write(self, value: str) -> None:
        if sys.platform != "win32":
            return
        try:
            import winreg
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.PATH) as k:
                winreg.SetValueEx(k, self.NAME, 0, winreg.REG_SZ, value)
        except Exception:
            pass


def _to_date(s) -> Optional[_dt.date]:
    try:
        return _dt.date.fromisoformat(str(s)[:10]) if s else None
    except ValueError:
        return None


class LicenceManager:
    def __init__(self, state_file: str = STATE_FILE, public_key_hex: str = None,
                 registry=None, today: Callable[[], _dt.date] = _dt.date.today):
        self.state_file = state_file
        hex_key = PUBLIC_KEY_HEX if public_key_hex is None else public_key_hex
        try:
            self.public_key = bytes.fromhex(hex_key) if hex_key else b""
        except ValueError:
            self.public_key = b""
        self.registry = registry if registry is not None else _WinRegistry()
        self._today = today

    # ── storage ───────────────────────────────────────────────────────────────
    def _load(self) -> dict:
        try:
            with open(self.state_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save(self, data: dict) -> None:
        try:
            os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    # ── public API ────────────────────────────────────────────────────────────
    def status(self) -> LicenceStatus:
        """Work out the current state and record today as seen."""
        data = self._load()
        today = self._today()
        last_seen = _to_date(data.get("last_seen"))
        effective = max(today, last_seen) if last_seen else today

        starts = [d for d in (_to_date(data.get("first_run")), _to_date(self.registry.read())) if d]
        first_run = min(starts) if starts else today
        if first_run > effective:  # a date in the future is not believable
            first_run = effective

        data["first_run"] = first_run.isoformat()
        data["last_seen"] = effective.isoformat()
        self._save(data)
        if self.registry.read() != data["first_run"]:
            self.registry.write(data["first_run"])

        key = data.get("key")
        if key:
            try:
                info = parse_key(key, self.public_key)
                if info.expired_on(effective):
                    return LicenceStatus(LICENCE_ENDED, licence=info)
                return LicenceStatus(LICENSED, licence=info)
            except KeyError_:
                pass  # a stored key that no longer checks out falls back to the trial

        days_left = TRIAL_DAYS - (effective - first_run).days
        if days_left > 0:
            return LicenceStatus(TRIAL, days_left=days_left)
        return LicenceStatus(TRIAL_ENDED)

    def activate(self, key_text: str):
        """Check and store a key. Returns (ok, message)."""
        key = clean_key(key_text)
        if not key:
            return False, "Paste your licence key first."
        try:
            info = parse_key(key, self.public_key)
        except KeyError_ as e:
            return False, str(e)
        today = max(self._today(), _to_date(self._load().get("last_seen")) or self._today())
        if info.expired_on(today):
            return False, f"That key ended on {info.expires:%d %b %Y}."
        data = self._load()
        data["key"] = key
        self._save(data)
        return True, self.status().describe()

    def deactivate(self) -> None:
        data = self._load()
        data.pop("key", None)
        self._save(data)
