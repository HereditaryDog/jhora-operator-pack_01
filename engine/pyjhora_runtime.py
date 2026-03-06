from __future__ import annotations

import dataclasses
import json
import os
from typing import Any, Literal

import swisseph as swe


def apply_pyjhora_compat_patches(*, ayanamsa_mode: str) -> dict[str, Any]:
    """Apply runtime patches needed to make PyJHora usable in a stable way.

    Why needed:
    - PyJHora 4.7.0 default ayanamsa is TRUE_PUSHYA.
    - With Swiss Ephemeris + certain sidereal modes (notably TRUE_PUSHYA),
      using FLG_SWIEPH for lunar nodes can error: "outside Moshier planet range".
    - Switching calc engine to MOSEPH (FLG_MOSEPH) for those flags avoids the error.

    This function is intentionally narrow + explicit so that we can reproduce
    the same behavior on the replica Mac mini.
    """
    from jhora.panchanga import drik

    patches: dict[str, Any] = {"patched": False, "reason": None}

    # Normalize
    ay = (ayanamsa_mode or "").strip().upper()

    # Always set ayanamsa mode explicitly (avoid library defaults drifting)
    drik.set_ayanamsa_mode(ay)

    # Patch only when TRUE_PUSHYA is used (the mode we observed breaking)
    if ay == "TRUE_PUSHYA":
        # Replace SWIEPH engine bit with MOSEPH.
        # Keep other bits: SIDEREAL, TRUEPOS, SPEED, NONUT, NOGDEFL, etc.
        before = drik.PLANET_FLAGS
        drik.PLANET_FLAGS = (drik.PLANET_FLAGS & ~swe.FLG_SWIEPH) | swe.FLG_MOSEPH
        after = drik.PLANET_FLAGS
        patches.update(
            {
                "patched": True,
                "reason": "TRUE_PUSHYA + SWIEPH causes node calc range error; switched flags to MOSEPH",
                "PLANET_FLAGS_before": before,
                "PLANET_FLAGS_after": after,
            }
        )

    return patches


@dataclasses.dataclass(frozen=True)
class BirthInput:
    name: str
    date: str  # YYYY-MM-DD
    time: str  # HH:MM:SS
    tz: float
    location_name: str
    lat: float
    lon: float


def load_input(path: str) -> tuple[BirthInput, dict[str, Any]]:
    data = json.loads(open(path, "r", encoding="utf-8").read())
    birth = data["birth"]
    loc = birth["location"]
    settings = data.get("settings", {})
    bi = BirthInput(
        name=data.get("name", "Unknown"),
        date=birth["date"],
        time=birth["time"],
        tz=float(birth["timezone"]),
        location_name=loc.get("name", ""),
        lat=float(loc["lat"]),
        lon=float(loc["lon"]),
    )
    return bi, settings


def parse_date_time(date_str: str, time_str: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    y, m, d = [int(x) for x in date_str.split("-")]
    hh, mm, ss = [int(x) for x in time_str.split(":")]
    return (y, m, d), (hh, mm, ss)


def ensure_outdir(outdir: str) -> str:
    os.makedirs(outdir, exist_ok=True)
    return outdir
