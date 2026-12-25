"""Right to Walk engine: per-frame reviews (schema rtw-1) -> 100 m full checks per side, with score and band.

Scoring is a port of the Right to Walk project's own code (DeepanshuCFI/righttowalk @ 1b379ca, src/app.js):
  scoreOf():        yes = full weight, partly = half, no = 0, null/'cant' left out; score = round(got/max*100);
                    if i1 == 'no', items flagged nf count as 'no'; gate 'no' -> red band, else >=70 green, >=40 amber, else red.
  suggestFromObs(): i2 = 'no' if (>=1 off/fall kind and >=3 kinds) or >=4 kinds or >=2 off/fall kinds, else 'partly';
                    i7 = 'no' if any manhole/slab/dug, 'partly' if water only.
Answers derived from video (not asked of a person on the spot) are listed in `auto` with the reason, so a reader can
tell an observed answer from an inferred one.
"""
from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SPEC_PATH = Path(__file__).with_name("spec.json")
METHOD = "footpath-check-v1.3 (video review)"


@lru_cache(maxsize=1)
def load_spec() -> Dict[str, Any]:
    return json.loads(SPEC_PATH.read_text())


def kinds_by_id() -> Dict[str, Dict]:
    return {k["id"]: k for k in load_spec()["kinds"]}


def items() -> List[Dict]:
    return [q for q in load_spec()["questions"] if q["weight"]]


# ------------------------------------------------------------------------------------------------ project method
def score_answers(a: Dict[str, Optional[str]]) -> Dict[str, Any]:
    """Port of scoreOf() in righttowalk src/app.js."""
    got = mx = n = 0.0
    fails = []
    for it in items():
        v = a.get(it["id"])
        if a.get("i1") == "no" and it.get("nf"):
            v = "no"
        if v is None or v == "cant":
            continue
        mx += it["weight"]
        n += 1
        if v == "yes":
            got += it["weight"]
        elif v == "partly":
            got += it["weight"] / 2
            fails.append((it, v))
        else:
            fails.append((it, v))
    s = round(got / mx * 100) if mx else None
    band = None
    if s is not None:
        band = "r" if a.get("gate") == "no" else ("g" if s >= 70 else ("a" if s >= 40 else "r"))
    fails.sort(key=lambda f: -f[0]["weight"])
    return {"score": s, "band": band, "n_items": int(n), "max_weight": mx,
            "fails": [{"id": it["id"], "label": it["label_en"], "answer": v, "weight": it["weight"]} for it, v in fails]}


def suggest_from_obs(counts: Dict[str, int]) -> Dict[str, Optional[str]]:
    """Port of suggestFromObs() for a set of kind counts."""
    kb = kinds_by_id()
    total = sum(counts.values())
    off = sum(n for k, n in counts.items() if kb[k]["effect"] in ("off", "fall"))
    out: Dict[str, Optional[str]] = {"i2": None, "i7": None}
    if total:
        out["i2"] = "no" if (off >= 1 and total >= 3) or total >= 4 else ("no" if off >= 2 else "partly")
    if any(counts.get(k) for k in ("manhole", "slab", "dug")):
        out["i7"] = "no"
    elif counts.get("water"):
        out["i7"] = "partly"
    return out


def road_class(divider: Optional[bool], lanes: Optional[int], through: Optional[bool], gates: Optional[bool]) -> Optional[str]:
    """Port of roadClass() in righttowalk src/app.js."""
    if divider is None or lanes is None or through is None or gates is None:
        return None
    if divider and lanes >= 3:
        return "arterial"
    if divider or (lanes >= 2 and through):
        return "subarterial"
    if lanes >= 2 or through:
        return "collector"
    if gates:
        return "local"
    return "collector"


BAND_NAME = {b["id"]: b["name_en"] for b in load_spec()["bands"]}
_RANK3 = {"no": 0, "partly": 1, "yes": 2}


def _worst(vals: Iterable[Optional[str]]) -> Optional[str]:
    v = [x for x in vals if x is not None]
    return min(v, key=lambda x: _RANK3[x]) if v else None


def _best(vals: Iterable[Optional[str]]) -> Optional[str]:
    v = [x for x in vals if x is not None]
    return max(v, key=lambda x: _RANK3[x]) if v else None


def _share(vals: Iterable[Optional[bool]]) -> Optional[float]:
    v = [x for x in vals if x is not None]
    return sum(1 for x in v if x) / len(v) if v else None


# ------------------------------------------------------------------------------------------------ loading reviews
def load_reviews(review_dir: Path, clips: List[str], frame_counts: Dict[str, int], speed_mps: float,
                 clip_speed: Optional[Dict[str, float]] = None) -> List[Dict]:
    """Frames of one side in walking order, each with a continuous chainage along the side.
    clip_speed overrides the walking speed for a clip (e.g. the walker stood still for much of it)."""
    out, offset = [], 0.0
    for clip in clips:
        speed_c = (clip_speed or {}).get(clip, speed_mps)
        d = Path(review_dir) / clip
        for p in sorted(d.glob("frame_*.json")):
            j = json.loads(p.read_text())
            idx = int(j.get("frame_index", int(p.stem.split("_")[1])))
            out.append({"clip": clip, "index": idx, "t": float(idx), "chainage_m": offset + idx * speed_c,
                        "usable": bool(j.get("usable", True)), "rtw": j.get("rtw") or {}, "file": str(p)})
        offset += frame_counts.get(clip, 0) * speed_c
    return out


# ------------------------------------------------------------------------------------------------ one 100 m check
def evaluate_segment(frames: List[Dict], seg_len_m: float) -> Dict[str, Any]:
    use = [f for f in frames if f["usable"]]
    R = [f["rtw"] for f in use]
    auto: Dict[str, str] = {}
    counts: Counter = Counter()
    evidence: Dict[str, List[str]] = {}
    for f in use:
        for k in f["rtw"].get("kinds") or []:
            if k.get("new"):
                counts[k["id"]] += 1
                evidence.setdefault(k["id"], []).append(f"{f['clip']}#{f['index']}")
    a: Dict[str, Optional[str]] = {}

    stepped = [f for f in use if f["rtw"].get("stepped_onto_road")]
    # sample spacing: frames are reviewed every few seconds; require reasonable coverage before saying 'yes'
    coverage = min(1.0, len(use) * 5.0 / max(seg_len_m, 1.0))
    if stepped:
        a["gate"] = "no"
        auto["gate"] = f"walker had to step onto the road at {len(stepped)} reviewed point(s): " + \
                       ", ".join(f"{f['clip']}#{f['index']}" for f in stepped[:4])
    elif coverage >= 0.6:
        a["gate"] = "yes"
    else:
        a["gate"] = None
        auto["gate"] = f"too few usable frames to judge the whole 100 m ({len(use)})"

    sh = _share(r.get("on_footpath") for r in R)
    a["i1"] = None if sh is None else ("yes" if sh >= 0.5 else "no")

    sug = suggest_from_obs(dict(counts))
    if sug["i2"] is not None:
        a["i2"] = sug["i2"]
        auto["i2"] = f"suggested from {sum(counts.values())} obstruction(s) counted (project rule)"
    else:
        a["i2"] = "yes" if use else None

    cross = [r.get("crossing") for r in R if r.get("crossing_in_view")]
    if any(c is not None for c in cross):
        a["i3"] = _best(cross)
    elif use:
        a["i3"] = "no"
        auto["i3"] = "no crossing point seen in this 100 m"
    else:
        a["i3"] = None

    st = [r.get("slow_traffic") for r in R if r.get("slow_traffic") is not None]
    a["i4"] = None if not st else ("yes" if st.count("yes") > st.count("no") else "no")

    a["i5"] = _worst(r.get("two_abreast") for r in R)

    ramps = [r.get("ramp_tactile") for r in R if r.get("side_access_in_view")]
    a["i6"] = _worst(ramps) if any(x is not None for x in ramps) else None
    if a["i6"] is None:
        auto["i6"] = "no side road, gate or crossing kerb seen; item left out"

    surf = _worst(r.get("surface") for r in R)
    a["i7"] = _worst([surf, sug["i7"]])
    if sug["i7"] is not None and sug["i7"] != surf:
        auto["i7"] = "includes the project rule: manhole, slab or dug -> no; water -> partly"

    night = [r for r in R if r.get("night")]
    if night:
        lv = _share(r.get("streetlight_visible") for r in night)
        a["i8"] = None if lv is None else ("yes" if lv >= 0.7 else "no")
    else:
        a["i8"] = "cant"
        auto["i8"] = "daytime video: lighting cannot be judged (left out, as in the app)"

    kh = [r.get("kerb_height_ok") for r in R]
    dips = [r.get("dips_to_road_level") for r in R]
    if any(x == "no" for x in kh) or any(dips):
        a["i9"] = "no"
    elif any(x == "yes" for x in kh):
        a["i9"] = "yes"
    else:
        a["i9"] = None

    bu = _share(r.get("buffer") for r in R)
    ss = _share(r.get("shade_or_seat") for r in R)
    a["i10"] = None if bu is None or ss is None else ("yes" if bu >= 0.5 and ss >= 0.5 else "no")

    sc = score_answers(a)
    kb = kinds_by_id()
    ids = sorted(counts, key=lambda k: (k != "manhole", -counts[k]))
    asks, seen = [], set()
    for k in ids:
        if kb[k]["fix"] not in seen:
            seen.add(kb[k]["fix"])
            asks.append({"kind": k, "name": kb[k]["name_en"], "fix": kb[k]["fix"], "who_must_fix": kb[k]["who_must_fix"], "rule": kb[k]["rule"]})
    widths = [r.get("clear_width_m") for r in R if isinstance(r.get("clear_width_m"), (int, float))]
    land = Counter(r.get("land_use") for r in R if r.get("land_use"))
    return {"answers": a, "auto": auto, "obs": dict(counts), "evidence": evidence, **sc, "band_name": BAND_NAME.get(sc["band"]),
            "frames_reviewed": len(frames), "frames_usable": len(use), "stepped_points": len(stepped),
            "min_clear_width_m": min(widths) if widths else None, "land_use": land.most_common(1)[0][0] if land else None,
            "asks": asks[:3]}


# ------------------------------------------------------------------------------------------------ one side of a road
def evaluate_side(frames: List[Dict], side: str, seg_len_m: float = 100.0, min_last_m: float = 50.0,
                  length_m: Optional[float] = None) -> Dict[str, Any]:
    if not frames:
        return {"side": side, "length_m": 0, "segments": [], "summary": {}}
    L = length_m if length_m is not None else max(f["chainage_m"] for f in frames)
    edges = [0.0]
    while edges[-1] + seg_len_m < L:
        edges.append(edges[-1] + seg_len_m)
    if len(edges) > 1 and L - edges[-1] < min_last_m:
        edges.pop()   # a short tail joins the previous check
    edges.append(L)
    segs = []
    for i in range(len(edges) - 1):
        lo, hi = edges[i], edges[i + 1]
        fr = [f for f in frames if lo <= f["chainage_m"] < hi or (i == len(edges) - 2 and f["chainage_m"] >= hi)]
        ev = evaluate_segment(fr, hi - lo)
        clips = sorted({f["clip"] for f in fr}, key=lambda c: [f["clip"] for f in frames].index(c))
        segs.append({"check_id": f"{side[:1].upper()}{i + 1:02d}", "side": side, "from_m": round(lo), "to_m": round(hi),
                     "clips": clips, "first_frame": f"{fr[0]['clip']}#{fr[0]['index']}" if fr else None,
                     "last_frame": f"{fr[-1]['clip']}#{fr[-1]['index']}" if fr else None, **ev})
    return {"side": side, "length_m": round(L), "segments": segs, "summary": summarise(segs, L)}


def summarise(segs: List[Dict], length_m: float) -> Dict[str, Any]:
    scored = [s for s in segs if s["score"] is not None]
    kinds = Counter()
    for s in segs:
        kinds.update(s["obs"])
    per100 = {k: round(v / max(length_m, 1) * 100, 1) for k, v in kinds.items()}
    gate_known = [s for s in segs if s["answers"].get("gate") in ("yes", "no")]
    item_fail = Counter()
    for s in segs:
        for f in s["fails"]:
            item_fail[f["id"]] += 1 if f["answer"] == "no" else 0.5
    return {"checks": len(segs), "checks_scored": len(scored),
            "mean_score": round(sum(s["score"] for s in scored) / len(scored)) if scored else None,
            "min_score": min((s["score"] for s in scored), default=None), "max_score": max((s["score"] for s in scored), default=None),
            "bands": dict(Counter(s["band"] for s in scored)),
            "gate_tested": len(gate_known), "gate_pass": sum(1 for s in gate_known if s["answers"]["gate"] == "yes"),
            "kinds": dict(kinds.most_common()), "kinds_per_100m": per100, "kinds_total": sum(kinds.values()),
            "item_shortfall": dict(item_fail.most_common()),
            "frames_reviewed": sum(s["frames_reviewed"] for s in segs), "frames_usable": sum(s["frames_usable"] for s in segs)}


def to_dataset_rows(road: Dict, side_res: Dict) -> List[Dict]:
    """Rows shaped like the Right to Walk app's submitRow() (mode 'full'), marked status 'test' because they come from
    a video review, not a person answering on the spot."""
    rows = []
    for s in side_res["segments"]:
        rows.append({"id": f"{road.get('slug', 'road')}-{s['check_id']}", "mode": "full", "method": METHOD,
                     "lat": None, "lon": None, "length_m": s["to_m"] - s["from_m"], "side": side_res["side"].lower(),
                     "road": road.get("road"), "sector": road.get("area"), "land": s.get("land_use"),
                     "road_class": road.get("road_class"), "owner": road.get("owner", "unknown"),
                     "gate": s["answers"].get("gate"), "answers": s["answers"], "obs": s["obs"], "score": s["score"],
                     "band": s["band"], "anchor": None, "ped_count": None, "lang": "en", "status": "test",
                     "source": "CFI Road Auditor video review", "date": road.get("date"),
                     "chainage_from_m": s["from_m"], "chainage_to_m": s["to_m"], "auto": s["auto"]})
    return rows
