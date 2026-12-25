"""Validate RTW per-frame review files (schema rtw-1). Usage: python -m cfi_road_auditor.rtw.validate <review_dir> [...]"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

KINDS = {"parked", "vendor", "shop", "ramp", "electric", "green", "manhole", "slab", "dug", "waste", "furniture",
         "water", "riding", "cattle", "shrine"}
TRI = {"yes", "partly", "no", None}
YN = {"yes", "no", None}
BOOLN = {True, False, None}
LAND = {"homes", "shops", "city", "sensitive", "other", None}
FIELDS = {"on_footpath": BOOLN, "stepped_onto_road": BOOLN, "two_abreast": YN, "surface": TRI, "crossing_in_view": BOOLN,
          "crossing": TRI, "slow_traffic": YN, "side_access_in_view": BOOLN, "ramp_tactile": YN, "kerb_height_ok": YN,
          "dips_to_road_level": BOOLN, "buffer": BOOLN, "shade_or_seat": BOOLN, "streetlight_visible": BOOLN, "night": BOOLN,
          "land_use": LAND}


def check_file(p: Path) -> list:
    errs = []
    try:
        j = json.loads(p.read_text())
    except Exception as e:
        return [f"not valid JSON: {e}"]
    if j.get("schema") != "rtw-1":
        errs.append("schema must be 'rtw-1'")
    try:
        idx = int(p.stem.split("_")[1])
        if j.get("frame_index") != idx:
            errs.append(f"frame_index {j.get('frame_index')} does not match file name ({idx})")
    except Exception:
        errs.append("file name must be frame_<6 digits>.json")
    if j.get("clip") != p.parent.name:
        errs.append(f"clip '{j.get('clip')}' does not match folder '{p.parent.name}'")
    if not isinstance(j.get("usable"), bool):
        errs.append("usable must be true/false")
    r = j.get("rtw")
    if not isinstance(r, dict):
        return errs + ["missing rtw object"]
    for k, allowed in FIELDS.items():
        if k not in r:
            errs.append(f"rtw.{k} missing")
        elif r[k] not in allowed:
            errs.append(f"rtw.{k}={r[k]!r} not in {sorted(map(str, allowed))}")
    cw = r.get("clear_width_m")
    if cw is not None and not (isinstance(cw, (int, float)) and 0 <= cw <= 15):
        errs.append("rtw.clear_width_m must be a number 0-15 or null")
    if r.get("crossing") is not None and r.get("crossing_in_view") is not True:
        errs.append("rtw.crossing given but crossing_in_view is not true")
    if r.get("ramp_tactile") is not None and r.get("side_access_in_view") is not True:
        errs.append("rtw.ramp_tactile given but side_access_in_view is not true")
    kinds = r.get("kinds")
    if not isinstance(kinds, list):
        errs.append("rtw.kinds must be a list")
    else:
        for i, kd in enumerate(kinds):
            if not isinstance(kd, dict) or kd.get("id") not in KINDS:
                errs.append(f"rtw.kinds[{i}].id must be one of {sorted(KINDS)}")
                continue
            if not isinstance(kd.get("new"), bool):
                errs.append(f"rtw.kinds[{i}].new must be true/false")
            b = kd.get("bbox")
            if b is not None and not (isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in b)
                                      and b[0] < b[2] and b[1] < b[3]):
                errs.append(f"rtw.kinds[{i}].bbox must be [x1,y1,x2,y2] in 0-1 with x1<x2, y1<y2")
    if j.get("usable") is False and r.get("kinds"):
        errs.append("unusable frame must have no kinds")
    return errs


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    n, bad, kinds, stepped, unusable = 0, 0, Counter(), 0, 0
    for root in argv:
        for p in sorted(Path(root).rglob("frame_*.json")):
            n += 1
            errs = check_file(p)
            if errs:
                bad += 1
                for e in errs:
                    print(f"{p}: {e}")
                continue
            j = json.loads(p.read_text())
            unusable += not j["usable"]
            stepped += bool(j["rtw"].get("stepped_onto_road"))
            kinds.update(k["id"] for k in j["rtw"]["kinds"] if k.get("new"))
    print(f"{n} files, {bad} with errors, {unusable} unusable, {stepped} stepped_onto_road, new kinds: {dict(kinds)}")
    return 1 if bad or not n else 0


if __name__ == "__main__":
    sys.exit(main())
