"""Crash records (police FIR / iRAD / state crash database exports) joined to the surveyed chainage.

IRC:SP:88-2019 asks the auditor to review crash history before the site visit (Stage-5 checklist item 2), and the
MoRTH black-spot protocol defines a black spot as a stretch of about 500 m where, over the last three calendar years,
either 5 crashes involving fatalities / grievous injuries or 10 fatalities were recorded. No camera can see that, so
the audit takes a CSV and places each record on the chainage.

Accepted columns (case-insensitive; the first matching name is used):
    position : lat/latitude + lon/lng/longitude   or   chainage_m/chainage/km (km is multiplied by 1000)
    date     : date / accident_date / dt   (ISO or dd/mm/yyyy; used for the period note only)
    time     : time / hour                  (18:00-06:00 counts as night)
    severity : severity / accident_severity / type   (fatal, grievous, minor, non-injury / PDO, or codes F / GI / MI / NI)
    killed   : killed / fatalities / persons_killed  (optional; a fatal record with no count = 1)
    injured  : injured / grievously_injured          (optional)
    road_user: road_user / victim / victim_type      (pedestrian, cyclist, two_wheeler ... free text, matched on keywords)
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Sequence

from ..schemas import GeoPoint, RoadModel
from .gps import cumulative_chainage, haversine_m

MAX_OFFSET_M = 40.0        # a record further than this from the surveyed track is "off the surveyed road"
WINDOW_M = 500.0           # MoRTH black-spot stretch length
BLACK_SPOT_FG = 5          # fatal + grievous crashes in WINDOW_M over 3 years
BLACK_SPOT_FATALITIES = 10

_POS = {"lat": ("lat", "latitude", "y"), "lon": ("lon", "lng", "long", "longitude", "x"),
        "chainage": ("chainage_m", "chainage", "ch_m"), "km": ("km", "chainage_km")}
_COLS = {"date": ("date", "accident_date", "crash_date", "dt", "occurred_on"), "time": ("time", "hour", "accident_time"),
         "severity": ("severity", "accident_severity", "crash_severity", "type", "nature"),
         "killed": ("killed", "fatalities", "persons_killed", "no_of_killed", "deaths"),
         "injured": ("injured", "grievously_injured", "persons_injured", "no_of_injured"),
         "road_user": ("road_user", "victim", "victim_type", "victim_category", "user")}
_SEV = (("fatal", ("fatal", "death", "killed", "f")), ("grievous", ("grievous", "serious", "gi", "g", "major")),
        ("minor", ("minor", "simple", "mi", "m", "slight")), ("non_injury", ("non", "pdo", "property", "ni", "damage")))
_USER = (("pedestrian", ("pedestrian", "ped", "walker", "foot")), ("cyclist", ("cycl", "bicycle")),
         ("two_wheeler", ("two", "2w", "motorcycl", "scooter", "bike", "rider")), ("car", ("car", "lmv", "jeep", "taxi")),
         ("truck", ("truck", "hmv", "lorry", "bus", "tempo")))


@dataclass
class CrashRecord:
    severity: str                       # fatal | grievous | minor | non_injury
    killed: int = 0
    injured: int = 0
    lat: Optional[float] = None
    lon: Optional[float] = None
    chainage_m: Optional[float] = None
    date: Optional[str] = None
    night: Optional[bool] = None
    road_user: str = "unknown"
    raw: Dict[str, str] = field(default_factory=dict)
    offset_m: Optional[float] = None    # distance from the surveyed track once placed


def _pick(row: Dict[str, str], names: Sequence[str]) -> Optional[str]:
    for n in names:
        if n in row and str(row[n]).strip() != "":
            return str(row[n]).strip()
    return None


def _num(v: Optional[str]) -> Optional[float]:
    if v is None:
        return None
    try:
        return float(re.sub(r"[^0-9.\-]", "", v)) if re.search(r"\d", v) else None
    except ValueError:
        return None


def _match(v: Optional[str], table, default: str) -> str:
    if not v:
        return default
    s = v.strip().lower()
    for name, keys in table:
        if s == name or any(s == k or k in s for k in keys if len(k) > 2) or s in keys:
            return name
    return default


def _night(v: Optional[str]) -> Optional[bool]:
    if not v:
        return None
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", v.lower())
    if not m:
        return None
    h = int(m.group(1)) % 24
    if m.group(3) == "pm" and h < 12:
        h += 12
    if m.group(3) == "am" and h == 12:
        h = 0
    return h >= 18 or h < 6


def _date(v: Optional[str]) -> Optional[str]:
    if not v:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d.%m.%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d/%m/%y"):
        try:
            return datetime.strptime(v.strip()[:19], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return v.strip()


def load_crashes(path: str) -> List[CrashRecord]:
    out: List[CrashRecord] = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rd = csv.DictReader(fh)
        for raw in rd:
            row = {(k or "").strip().lower().replace(" ", "_"): (v or "") for k, v in raw.items()}
            sev = _match(_pick(row, _COLS["severity"]), _SEV, "unknown")
            killed = _num(_pick(row, _COLS["killed"]))
            injured = _num(_pick(row, _COLS["injured"]))
            if sev == "unknown":
                sev = "fatal" if (killed or 0) > 0 else ("grievous" if (injured or 0) > 0 else "unknown")
            if sev == "fatal" and not killed:
                killed = 1
            ch = _num(_pick(row, _POS["chainage"]))
            if ch is None:
                km = _num(_pick(row, _POS["km"]))
                ch = km * 1000.0 if km is not None else None
            out.append(CrashRecord(severity=sev, killed=int(killed or 0), injured=int(injured or 0),
                                   lat=_num(_pick(row, _POS["lat"])), lon=_num(_pick(row, _POS["lon"])), chainage_m=ch,
                                   date=_date(_pick(row, _COLS["date"])), night=_night(_pick(row, _COLS["time"])),
                                   road_user=_match(_pick(row, _COLS["road_user"]), _USER, "unknown"), raw=row))
    return out


def place_on_track(records: Sequence[CrashRecord], track: Sequence[GeoPoint], max_offset_m: float = MAX_OFFSET_M) -> None:
    """Fill chainage_m from lat/lon by the nearest surveyed track point (in place). Records already carrying a chainage
    are left alone; records further than max_offset_m from the track stay unplaced (offset recorded)."""
    if len(track) < 2:
        return
    chs = cumulative_chainage(track)
    for r in records:
        if r.chainage_m is not None or r.lat is None or r.lon is None:
            continue
        best_i, best_d = None, float("inf")
        for i, p in enumerate(track):
            d = haversine_m(r.lat, r.lon, p.lat, p.lon)
            if d < best_d:
                best_i, best_d = i, d
        r.offset_m = best_d
        if best_i is not None and best_d <= max_offset_m:
            r.chainage_m = float(chs[best_i])


def attach_crashes(rm: RoadModel, records: Sequence[CrashRecord], period_years: float = 3.0, source: str = "") -> Dict:
    """Per-segment crash metrics (counts in the segment, and fatal+grievous / fatalities in the 500 m window centred on it,
    scaled to a 3-year period when the records cover a different span) + a context block for the report."""
    place_on_track(records, rm.track)
    placed = [r for r in records if r.chainage_m is not None and -WINDOW_M / 2 <= r.chainage_m <= rm.length_m + WINDOW_M / 2]
    scale = 3.0 / period_years if period_years and period_years > 0 else 1.0
    for seg in rm.segments:
        inside = [r for r in placed if seg.start_m <= r.chainage_m < seg.end_m or (seg is rm.segments[-1] and r.chainage_m == seg.end_m)]
        mid = (seg.start_m + seg.end_m) / 2
        window = [r for r in placed if abs(r.chainage_m - mid) <= WINDOW_M / 2]
        seg.metrics["crashes_total"] = float(len(inside))
        seg.metrics["crashes_fatal"] = float(sum(1 for r in inside if r.severity == "fatal"))
        seg.metrics["crashes_grievous"] = float(sum(1 for r in inside if r.severity == "grievous"))
        seg.metrics["fatalities"] = float(sum(r.killed for r in inside))
        seg.metrics["crashes_pedestrian"] = float(sum(1 for r in inside if r.road_user == "pedestrian"))
        seg.metrics["crashes_night"] = float(sum(1 for r in inside if r.night))
        seg.metrics["crashes_fg_500m_3yr"] = round(sum(1 for r in window if r.severity in ("fatal", "grievous")) * scale, 2)
        seg.metrics["fatalities_500m_3yr"] = round(sum(r.killed for r in window) * scale, 2)
        for k in ("crashes_total", "crashes_fatal", "crashes_grievous", "fatalities", "crashes_pedestrian", "crashes_night",
                  "crashes_fg_500m_3yr", "fatalities_500m_3yr"):
            seg.metric_conf[k] = 0.9
        seg.flags["has_crash_data"] = True
    dates = sorted(r.date for r in records if r.date)
    info = {
        "source": source, "n_records": len(records), "n_placed": len(placed),
        "n_unplaced": len(records) - len(placed), "period_years": period_years,
        "from": dates[0] if dates else None, "to": dates[-1] if dates else None,
        "fatal": sum(1 for r in placed if r.severity == "fatal"), "grievous": sum(1 for r in placed if r.severity == "grievous"),
        "fatalities": sum(r.killed for r in placed), "pedestrian": sum(1 for r in placed if r.road_user == "pedestrian"),
        "night": sum(1 for r in placed if r.night),
        "black_spot_segments": [s.segment_id for s in rm.segments
                                if s.metrics.get("crashes_fg_500m_3yr", 0) >= BLACK_SPOT_FG or s.metrics.get("fatalities_500m_3yr", 0) >= BLACK_SPOT_FATALITIES],
    }
    rm.context["crash_data"] = info
    return info
