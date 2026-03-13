from __future__ import annotations

import json
from typing import Any

from jhora import const
from jhora.horoscope.chart import charts
from jhora.horoscope.chart import strength
from jhora.horoscope.dhasa.graha import vimsottari
from jhora.panchanga import drik
from jhora.panchanga.drik import Place

from .facts_contract import build_facts_bundle
from .pyjhora_runtime import BirthInput, parse_date_time


def compute_all(bi: BirthInput, settings: dict[str, Any]) -> dict[str, Any]:
    """Compute the full required output bundle.

    Scope (per your spec):
    - Natal D1: body longitude, nakshatra+pada, rasi
    - Navamsa D9
    - D2/D3/D4/D5/D6/D7/D8/D10/D11/D12/D16/D30/D60
    - Vimsottari Dasa

    Notes:
    - We compute Rasi chart positions once, then derive many vargas from it.
    - Some vargas need explicit chart methods; we keep defaults for now.
    """

    ayanamsa_mode = (settings.get("ayanamsa_mode") or "LAHIRI").strip().upper()
    use_true_nodes = bool(settings.get("use_true_nodes", True))
    include_western = bool(settings.get("include_western_planets", False))

    # Ayanamsa already set by runtime patcher, but set explicitly again for safety
    drik.set_ayanamsa_mode(ayanamsa_mode)

    (y, m, d), (hh, mm, ss) = parse_date_time(bi.date, bi.time)
    jd = __import__("jhora").utils.julian_day_number((y, m, d), (hh, mm, ss))

    place = Place(bi.location_name or "BirthPlace", bi.lat, bi.lon, bi.tz)

    # Core Rasi chart (includes Lagna + planets list in the required format)
    rasi_positions = charts.rasi_chart(jd, place, calculation_type="drik")

    # Helper: pack a divisional chart from rasi positions for vargas that accept rasi list
    def by_fn(fn_name: str, **kwargs: Any):
        fn = getattr(charts, fn_name)
        return fn(rasi_positions, **kwargs)

    # Divisional charts
    navamsa = by_fn("navamsa_chart", chart_method=1)
    hora = by_fn("hora_chart", chart_method=2)  # spec says D-2 (US) -> default to method 2 unless you specify otherwise
    drekkana = by_fn("drekkana_chart", chart_method=1)  # spec says D-3 (US)
    chaturthamsa = by_fn("chaturthamsa_chart", chart_method=1)
    panchamsa = by_fn("panchamsa_chart", chart_method=1)
    shashthamsa = by_fn("shashthamsa_chart", chart_method=1)
    saptamsa = by_fn("saptamsa_chart", chart_method=1)  # spec says (7-1) -> we can map later if you specify exact method
    ashtamsa = by_fn("ashtamsa_chart", chart_method=1)
    dasamsa = by_fn("dasamsa_chart", chart_method=1)  # spec says (5-8) -> confirm desired method mapping
    rudramsa = by_fn("rudramsa_chart", chart_method=1)
    dwadasamsa = by_fn("dwadasamsa_chart", chart_method=1)  # spec says (Trd) -> confirm
    shodasamsa = by_fn("shodasamsa_chart", chart_method=1)  # spec says (Rev) -> confirm
    trimsamsa = by_fn("trimsamsa_chart", chart_method=1)
    shashtyamsa = by_fn("shashtyamsa_chart", chart_method=1)  # spec says (RvAr) -> confirm

    # Panchanga / Nakshatra info for birth moment
    # drik.nakshatra returns detailed tuple; we keep full raw
    nak = drik.nakshatra(jd, place)

    # Vimsottari Dasa
    # Note: returns (seed tuple, list). Keep raw.
    vim = vimsottari.get_vimsottari_dhasa_bhukthi(
        jd,
        place,
        divisional_chart_factor=1,
        chart_method=1,
        dhasa_level_index=2,
        round_duration=True,
    )

    # Strength (Shadbala) - optional but useful for interpretation
    try:
        shadbala = strength.shad_bala(jd, place)
    except Exception as e:
        shadbala = {"error": str(e)}
    try:
        ishtaphala = strength._ishta_phala(jd, place)  # type: ignore[attr-defined]
    except Exception:
        ishtaphala = None

    facts = build_facts_bundle(
        natal_positions=rasi_positions,
        divisional={
            "D2_hora": hora,
            "D3_drekkana": drekkana,
            "D4_chaturthamsa": chaturthamsa,
            "D5_panchamsa": panchamsa,
            "D6_shashthamsa": shashthamsa,
            "D7_saptamsa": saptamsa,
            "D8_ashtamsa": ashtamsa,
            "D9_navamsa": navamsa,
            "D10_dasamsa": dasamsa,
            "D11_rudramsa": rudramsa,
            "D12_dwadasamsa": dwadasamsa,
            "D16_shodasamsa": shodasamsa,
            "D30_trimsamsa": trimsamsa,
            "D60_shashtyamsa": shashtyamsa,
        },
        shadbala=shadbala,
        ishtaphala=ishtaphala,
    )

    return {
        "meta": {
            "pyjhora": "4.7.0",
            "ayanamsa_mode": ayanamsa_mode,
            "use_true_nodes": use_true_nodes,
            "include_western_planets": include_western,
        },
        "input": {
            "name": bi.name,
            "jd": jd,
            "place": {
                "name": place.Place,
                "lat": place.latitude,
                "lon": place.longitude,
                "tz": place.timezone,
            },
            "birth": {"date": bi.date, "time": bi.time},
        },
        "natal": {
            "rasi_positions": rasi_positions,
            "nakshatra": nak,
        },
        "divisional": {
            "D2_hora": hora,
            "D3_drekkana": drekkana,
            "D4_chaturthamsa": chaturthamsa,
            "D5_panchamsa": panchamsa,
            "D6_shashthamsa": shashthamsa,
            "D7_saptamsa": saptamsa,
            "D8_ashtamsa": ashtamsa,
            "D9_navamsa": navamsa,
            "D10_dasamsa": dasamsa,
            "D11_rudramsa": rudramsa,
            "D12_dwadasamsa": dwadasamsa,
            "D16_shodasamsa": shodasamsa,
            "D30_trimsamsa": trimsamsa,
            "D60_shashtyamsa": shashtyamsa,
        },
        "dasa": {
            "vimsottari": vim,
        },
        "strength": {
            "shadbala": shadbala,
            "ishtaphala": ishtaphala,
        },
        "facts": facts,
    }
