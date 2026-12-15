"""IRC / MoRTH compliance rule engine.

Evaluates every rule in irc_rules.yaml against a RoadModel and returns (findings, compliance matrix).
Rules whose inputs are not available from the media (e.g. footpath width without segmentation/VLM) are
reported as *not_assessed* rather than silently passed - the coverage figure in the summary is honest.

Check types (see the YAML header for the field names):
  asset_conf, asset_attr, asset_size, asset_presence, asset_requires (OR over `requires`, AND over `requires_all`),
  asset_forbidden_near, asset_requires_metric, segment_metric, segment_flag, segment_requires_asset, density, spacing.
Threshold resolution: exact road class -> class group (urban/rural/expressway) -> terrain -> land_use (from
rm.context['land_use']) -> named tokens (min_radius_for_design_speed, sign_size_for_speed, posted_or_statutory_plus_10).
"""
from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

import yaml

from ..config import RULES_FILE
from ..geometry.road import irc_min_radius_table
from ..schemas import (Asset, AssetType, ComplianceItem, Evidence, Finding, Likelihood, Priority, RoadClass,
                       RoadModel, Segment, Severity)
from ..scoring.risk import risk_from

log = logging.getLogger(__name__)

CATEGORY_CODE = {
    "pavement": "PAV", "cross_section": "XS", "markings": "MRK", "pedestrian": "PED", "signs": "SGN",
    "traffic_calming": "TC", "intersection": "INT", "lighting": "LGT", "roadside": "RSH", "parking": "PRK",
    "encroachment": "ENC", "public_transport": "BUS", "work_zone": "WZ", "speed": "SPD", "cyclists": "NMT",
    "drainage": "DRN", "crash_history": "CRS", "general": "GEN",
}
STATUTORY_SPEED = {  # MoRTH S.O.1522(E) 2018, M1 vehicles; urban classes use design-speed based limits (conservative)
    RoadClass.EXPRESSWAY: 120, RoadClass.NATIONAL_HIGHWAY: 100, RoadClass.STATE_HIGHWAY: 100,
    RoadClass.MAJOR_DISTRICT_ROAD: 80, RoadClass.OTHER_DISTRICT_ROAD: 70, RoadClass.VILLAGE_ROAD: 60,
    RoadClass.URBAN_ARTERIAL: 70, RoadClass.URBAN_SUB_ARTERIAL: 60, RoadClass.URBAN_COLLECTOR: 50, RoadClass.URBAN_LOCAL: 30,
}
CHECKLIST_FILE = RULES_FILE.parent / "irc_sp88_checklist.yaml"
# metrics that come from records, not from the camera: the observation names the record, not the variable
_METRIC_PHRASES = {
    "crashes_fg_500m_3yr": ("fatal / grievous crashes in the 500 m window centred on the segment, scaled to 3 years", "MoRTH black-spot threshold"),
    "fatalities_500m_3yr": ("fatalities in the 500 m window centred on the segment, scaled to 3 years", "MoRTH black-spot threshold"),
    "crashes_fatal": ("fatal crash(es) recorded in the segment", ""),
    "crashes_pedestrian": ("pedestrian crash(es) recorded in the segment", ""),
}
ASSET_VALUES = {a.value for a in AssetType}


def load_rules(path=None) -> Dict[str, Any]:
    with open(path or RULES_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_checklist(path=None) -> Dict[str, Any]:
    with open(path or CHECKLIST_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def evaluate_checklist(compliance: Sequence[ComplianceItem], path=None):
    """Roll the per-rule compliance matrix up to the 66 IRC:SP:88 Stage-5 checklist questions."""
    from ..schemas import ChecklistItem
    by_rule = {c.rule_id: c for c in compliance}
    out = []
    for sec in load_checklist(path)["sections"]:
        for it in sec["items"]:
            cs = [by_rule[r] for r in it.get("rules", []) if r in by_rule]
            nf = sum(c.n_findings for c in cs)
            statuses = {c.status for c in cs}
            if not cs:
                status = "manual"
            elif "non_compliant" in statuses:
                status = "deficient"
            elif statuses <= {"not_applicable"}:
                status = "not_applicable"
            elif "compliant" in statuses and statuses <= {"compliant", "not_applicable"}:
                status = "satisfactory"
            elif "compliant" in statuses:
                status = "partially_assessed"
            else:
                status = "not_assessed"
            if it.get("manual") and status in ("satisfactory", "not_assessed"):
                status = "partially_assessed" if status == "satisfactory" else "manual"
            detail = "; ".join(f"{c.rule_id}:{c.status}" + (f"({c.n_findings})" if c.n_findings else "") for c in cs)
            out.append(ChecklistItem(section=str(sec["id"]), section_title=sec["title"], n=int(it["n"]), question=it["q"],
                                     rules=list(it.get("rules", [])), manual=bool(it.get("manual", False)), status=status, n_findings=nf, detail=detail))
    return out


def _group(rc: RoadClass, groups: Dict[str, List[str]]) -> str:
    for g, members in groups.items():
        if rc.value in members:
            return g
    return "urban"


def _cmp(value, op: str, thr, tol: float = 0.0) -> bool:
    """Compare with a measurement tolerance applied in the *lenient* direction for every operator."""
    if op == "<":
        return value < thr - tol
    if op == "<=":
        return value <= thr - tol
    if op == ">":
        return value > thr + tol
    if op == ">=":
        return value >= thr + tol
    if op == "==":
        return value == thr
    if op == "!=":
        return value != thr
    if op == "outside":
        lo, hi = thr
        return not (lo - tol <= value <= hi + tol)
    if op == "inside":
        lo, hi = thr
        return lo + tol <= value <= hi - tol
    if op == "in":
        return value in thr
    if op == "not_in":
        return value not in thr
    raise ValueError(op)


class RuleEngine:
    def __init__(self, rules: Optional[Dict[str, Any]] = None):
        self.db = rules or load_rules()
        self.rules: List[Dict[str, Any]] = self.db["rules"]
        self.groups = self.db["meta"]["class_groups"]
        self._counter: Dict[str, int] = defaultdict(int)

    # ------------------------------------------------------------------ helpers
    def _threshold(self, rule: Dict, thr, rm: RoadModel):
        if isinstance(thr, dict):
            if "land_use" in thr and isinstance(thr["land_use"], dict):
                lu = str(rm.context.get("land_use") or "default")
                t = thr["land_use"]
                return t.get(lu, t.get("default", next(iter(t.values()))))
            if rm.road_class.value in thr:
                return thr[rm.road_class.value]
            g = _group(rm.road_class, self.groups)
            if g in thr:
                return thr[g]
            if rm.terrain.value in thr:
                return thr[rm.terrain.value]
            return next(iter(thr.values()))
        if thr == "min_radius_for_design_speed":
            return irc_min_radius_table(rm.design_speed_kmph or 50)
        if thr == "sign_size_for_speed":
            v = rm.design_speed_kmph or 50
            if rm.road_class == RoadClass.EXPRESSWAY:
                return 1.5
            return 0.6 if v <= 50 else 0.75 if v <= 65 else 0.9 if v <= 80 else 1.2
        if thr == "posted_or_statutory_plus_10":
            return (rm.posted_speed_kmph or STATUTORY_SPEED[rm.road_class]) + 10
        return thr

    def _applies(self, rule: Dict, rm: RoadModel) -> bool:
        at = rule.get("applies_to")
        return True if not at else rm.road_class.value in at

    def _can_detect(self, rm: RoadModel, *asset_names: str) -> bool:
        caps = rm.context.get("capabilities") or {}
        if not caps:
            return True   # no capability info -> assume assessable
        return any(caps.get(a, False) for a in asset_names)

    def _severity(self, rule: Dict, asset: Optional[Asset] = None) -> Severity:
        sev = Severity(rule.get("severity", "medium"))
        sbs = rule.get("severity_by_size")
        if sbs and asset is not None and asset.size_m:
            for key, bands in sbs.items():
                val = asset.size_m[0] if key == "width_m" else asset.size_m[1]
                for lo, hi, s in bands:
                    if lo <= val < hi:
                        sev = Severity(s)
        sba = rule.get("severity_by_attr")   # {attr: {value: severity}}
        if sba and asset is not None:
            for attr, mapping in sba.items():
                v = asset.attributes.get(attr)
                if v is not None and str(v) in mapping:
                    sev = Severity(mapping[str(v)])
        return sev

    def _mk_finding(self, rule: Dict, rm: RoadModel, chainage: float, observed: str, asset: Optional[Asset] = None,
                    seg: Optional[Segment] = None, conf: float = 0.5, end: Optional[float] = None,
                    extra_tags: Sequence[str] = ()) -> Finding:
        sev = self._severity(rule, asset)
        lik = Likelihood(rule.get("likelihood", "occasional"))
        score, priority = risk_from(sev, lik)
        cat = rule["category"]
        geo = asset.geo if asset else (seg.start_geo if seg else None)
        ev: List[Evidence] = []
        if asset and asset.best_frame_path:
            ev.append(Evidence(frame_index=asset.best_frame_index, frame_path=asset.best_frame_path, bbox=asset.bbox_in_best_frame,
                               note=f"{asset.asset.value} seen in {asset.attributes.get('n_frames', 1)} frame(s), conf {asset.confidence:.2f}"))
        elif seg and seg.frame_indices:
            fr = next((f for f in rm.frames if f.index == seg.frame_indices[len(seg.frame_indices) // 2]), None)
            if fr:
                ev.append(Evidence(frame_index=fr.index, frame_path=fr.path, note="representative frame of segment"))
        tags = [rule.get("confidence", "medium") + "_standard_confidence", *rule.get("tags", []), *extra_tags]
        return Finding(
            finding_id="PENDING", rule_id=rule["id"], category=cat, title=rule["title"], description=rule["requirement"],
            standard_ref=rule["standard_ref"], requirement=rule["requirement"], observed=observed,
            chainage_m=float(chainage), chainage_end_m=end, geo=geo, side=asset.side if asset else None,
            severity=sev, likelihood=lik, risk_score=score, priority=priority,
            road_users_affected=list(rule.get("users", [])), recommendation=rule["recommendation"],
            responsible_agency=rule.get("agency", "Road owning agency"), confidence=float(conf), evidence=ev,
            tags=list(dict.fromkeys(tags)),
        )

    def _number(self, findings: List[Finding]) -> None:
        """Assign CFI-RSA-<km>+<mmm>-<CAT>-<nn> ids once the list is final (after merges), ordered by chainage per category."""
        counters: Dict[str, int] = defaultdict(int)
        for f in sorted(findings, key=lambda f: (f.category, f.chainage_m)):
            code = CATEGORY_CODE.get(f.category, "GEN")
            counters[code] += 1
            km = int(f.chainage_m // 1000); m = int(f.chainage_m % 1000)
            f.finding_id = f"CFI-RSA-{km:02d}+{m:03d}-{code}-{counters[code]:02d}"

    # ------------------------------------------------------------------ evaluation
    def evaluate(self, rm: RoadModel) -> Tuple[List[Finding], List[ComplianceItem]]:
        findings: List[Finding] = []
        compliance: List[ComplianceItem] = []
        assets_by = defaultdict(list)
        for a in rm.assets:
            assets_by[a.asset.value].append(a)
        for rule in self.rules:
            if not self._applies(rule, rm):
                compliance.append(ComplianceItem(rule_id=rule["id"], category=rule["category"], title=rule["title"],
                                                 standard_ref=rule["standard_ref"], status="not_applicable",
                                                 detail=f"not applicable to {rm.road_class.value}"))
                continue
            req_mode = rule.get("requires_mode")
            if req_mode and rm.context.get("survey_mode", "drive") != req_mode:
                where = "camera on the carriageway" if req_mode == "drive" else "camera on the footpath"
                compliance.append(ComplianceItem(rule_id=rule["id"], category=rule["category"], title=rule["title"],
                                                 standard_ref=rule["standard_ref"], status="not_assessed",
                                                 detail=f"needs a {req_mode} survey ({where})"))
                continue
            try:
                fs, status, detail = self._eval_rule(rule, rm, assets_by)
            except Exception as e:  # never let one rule kill the audit
                log.exception("rule %s failed", rule["id"])
                fs, status, detail = [], "not_assessed", f"engine error: {e}"
            fs = self._merge_near(fs, float(rule.get("merge_within_m", 3.0)))
            findings.extend(fs)
            compliance.append(ComplianceItem(rule_id=rule["id"], category=rule["category"], title=rule["title"],
                                             standard_ref=rule["standard_ref"], status=status, detail=detail, n_findings=len(fs)))
        self._number(findings)
        findings.sort(key=lambda f: (-f.risk_score, f.chainage_m))
        return findings, compliance

    def _eval_rule(self, rule, rm: RoadModel, assets_by) -> Tuple[List[Finding], str, str]:
        chk = rule["check"]
        t = chk["type"]
        fn = getattr(self, f"_chk_{t}", None)
        if fn is None:
            return [], "not_assessed", f"unknown check type {t}"
        return fn(rule, chk, rm, assets_by)

    # ---- shared pieces ---------------------------------------------------------
    @staticmethod
    def _items(assets_by, name: str, min_conf: float = 0.0) -> List[Asset]:
        if name == "sign_unknown":
            items = [a for k, v in assets_by.items() if k.startswith("sign_") for a in v]
        else:
            items = assets_by.get(name, [])
        return [a for a in items if a.confidence >= min_conf]

    def _segment_gate(self, chk, seg: Segment, rm: RoadModel) -> bool:
        """Segment-level pre-conditions shared by segment_* checks. True = evaluate this segment."""
        if "requires_metric" in chk:
            k, v = next(iter(chk["requires_metric"].items()))
            if seg.metrics.get(k) is None or seg.metrics.get(k) < v:
                return False
        if "requires_metric_any" in chk:
            k, v = next(iter(chk["requires_metric_any"].items()))
            if (seg.metrics.get(k) or 0) < v:
                return False
        if "requires_flag_false" in chk and seg.flags.get(chk["requires_flag_false"]):
            return False
        if "requires_flag_true" in chk and not seg.flags.get(chk["requires_flag_true"]):
            return False
        if "requires_flags" in chk:   # {flag: expected_bool, ...}
            for fl, want in chk["requires_flags"].items():
                if bool(seg.flags.get(fl, False)) != bool(want):
                    return False
        if "requires_count_zero" in chk:
            c = chk["requires_count_zero"]
            if seg.counts.get(c, 0) > 0:
                return False
        return True

    # ---- check implementations ------------------------------------------------
    def _chk_asset_conf(self, rule, chk, rm, assets_by):
        items = self._items(assets_by, chk["asset"], chk.get("min_conf", 0.3))
        if chk["asset"] == "pothole":   # footpath defects are reported under PED-011, carriageway potholes under PAV-*
            items = [a for a in items if a.attributes.get("where") != "footpath"]
        if "where" in chk:
            items = [a for a in items if a.attributes.get("where") == chk["where"]]
        fs = []
        for a in items:
            size = f", size {a.size_m[0]:.2f} x {a.size_m[1]:.2f} m" if a.size_m else ""
            note = f" - {a.attributes['note']}" if a.attributes.get("note") else ""
            obs = (f"{a.asset.value.replace('_', ' ')} detected at Ch. {a.chainage_m:.0f} m ({a.side}), confidence {a.confidence:.2f}{size}, "
                   f"seen in {a.attributes.get('n_frames', 1)} frame(s){note}")
            tags = ["low_confidence_detection"] if a.confidence < 0.5 else []
            fs.append(self._mk_finding(rule, rm, a.chainage_m, obs, asset=a, conf=a.confidence, extra_tags=tags))
        if not fs and not self._can_detect(rm, chk["asset"]):
            return fs, "not_assessed", f"no loaded detector / VLM pass can observe '{chk['asset']}'"
        return fs, ("non_compliant" if fs else "compliant"), f"{len(fs)} instance(s)"

    def _chk_asset_size(self, rule, chk, rm, assets_by):
        items = self._items(assets_by, chk["asset"], chk.get("min_conf", 0.3))
        if not items:
            return [], ("not_assessed" if not self._can_detect(rm, chk["asset"]) else "compliant"), f"no {chk['asset']} observed"
        thr = self._threshold(rule, chk["threshold"], rm)
        idx = 0 if chk.get("dim", "width") == "width" else 1
        fs, assessed = [], 0
        for a in items:
            if not a.size_m:
                continue
            assessed += 1
            val = a.size_m[idx]
            if _cmp(val, chk["op"], thr, float(chk.get("tolerance", 0.0))):
                fs.append(self._mk_finding(rule, rm, a.chainage_m, f"{chk.get('dim', 'width')} = {val:.2f} m (limit {chk['op']} {thr}) at Ch. {a.chainage_m:.0f} m", asset=a, conf=a.confidence))
        if assessed == 0:
            return [], "not_assessed", "size not measurable"
        return fs, ("non_compliant" if fs else "compliant"), f"{len(fs)}/{assessed}"

    def _chk_density(self, rule, chk, rm, assets_by):
        if rm.length_m < 200:
            return [], "not_assessed", "surveyed length < 200 m"
        if not self._can_detect(rm, chk["asset"]):
            return [], "not_assessed", f"no loaded detector can observe '{chk['asset']}'"
        n = len([a for a in assets_by.get(chk["asset"], []) if a.confidence >= chk.get("min_conf", 0.3) and a.attributes.get("where") != "footpath"])
        per_km = n / (rm.length_m / 1000.0)
        thr = chk["per_km_gt"]
        if per_km > thr:
            f = self._mk_finding(rule, rm, 0.0, f"{n} {chk['asset']}(s) over {rm.length_m:.0f} m = {per_km:.1f} per km (threshold {thr})", conf=0.7, end=rm.length_m)
            return [f], "non_compliant", f"{per_km:.1f}/km"
        return [], "compliant", f"{per_km:.1f}/km"

    def _chk_asset_attr(self, rule, chk, rm, assets_by):
        items = self._items(assets_by, chk["asset"], chk.get("min_conf", 0.0))
        if not items:
            return [], "not_assessed", f"no {chk['asset']} observed"
        thr = self._threshold(rule, chk["threshold"], rm)
        fs, assessed = [], 0
        for a in items:
            val = a.attributes.get(chk["attr"])
            if val is None:
                continue
            assessed += 1
            if _cmp(val, chk["op"], thr, float(chk.get("tolerance", 0.0))):
                obs = self._attr_phrase(a, chk["attr"], val, chk["op"], thr)
                fs.append(self._mk_finding(rule, rm, a.chainage_m, obs, asset=a, conf=min(a.confidence, 0.8)))
        if assessed == 0:
            return [], "not_assessed", f"attribute {chk['attr']} not measurable from media"
        return fs, ("non_compliant" if fs else "compliant"), f"{len(fs)}/{assessed} non-compliant"


    # human-readable phrasing of attribute checks (the register is read by engineers and citizens, not by the engine)
    _ATTR_WORDS = {
        "where": "located on the", "kind": "type", "condition": "condition", "countdown": "countdown timer", "working": "working",
        "marked": "marked", "signed": "signed", "barricaded": "barricaded", "covered": "covered", "flush": "flush with surface",
        "lateral_offset_m": "lateral offset from carriageway edge", "mounting_height_m": "mounting height", "residual_clear_width_m": "clear width left",
        "slope_ratio": "ramp slope", "speed_limit_kmph": "posted limit", "text": "legend",
    }
    _ASSET_WORDS = {"pothole": "surface defect (pothole / broken or sunken pavers)", "debris": "debris / construction material",
                    "footpath_obstruction": "footpath obstruction", "sign_unknown": "sign"}

    def _attr_phrase(self, a: Asset, attr: str, val, op: str, thr) -> str:
        name = self._ASSET_WORDS.get(a.asset.value, a.asset.value.replace("_", " "))
        side = f", {a.side}" if a.side and a.side != "centre" else ""
        note = f" - {a.attributes['note']}" if a.attributes.get("note") else ""
        word = self._ATTR_WORDS.get(attr, attr.replace("_", " "))
        if isinstance(val, bool):
            state = word if val else f"no {word}"
            return f"{name} at Ch. {a.chainage_m:.0f} m{side}: {state}{note}"
        if attr == "where":
            return f"{name} at Ch. {a.chainage_m:.0f} m{side}, {word} {val}{note}"
        if isinstance(val, (int, float)):
            unit = " m" if attr.endswith("_m") else (" km/h" if "kmph" in attr else "")
            if isinstance(thr, (list, tuple)):
                lim = f"outside {thr[0]:g}-{thr[-1]:g}{unit}" if op in ("not_in", "outside", "not_between") else f"required within {thr[0]:g}-{thr[-1]:g}{unit}"
            else:
                lim = {"<": "minimum", "<=": "minimum", ">": "maximum", ">=": "maximum"}.get(op, "required") + f" {thr:g}{unit}"
            return f"{name} at Ch. {a.chainage_m:.0f} m{side}: {word} {val:g}{unit} ({lim}){note}"
        v = str(val).replace("_", " ")
        return f"{name} at Ch. {a.chainage_m:.0f} m{side}: {word} {v}{note}"

    def _chk_asset_presence(self, rule, chk, rm, assets_by):
        if rm.length_m < chk.get("min_length_m", 0):
            return [], "not_assessed", f"surveyed length {rm.length_m:.0f} m < {chk.get('min_length_m')} m"
        alts = chk.get("alt_assets", [])
        can_text = bool((rm.context.get("capabilities") or {}).get("sign_speed_limit")) or bool(rm.context.get("vlm_used"))
        if not self._can_detect(rm, chk["asset"]) and not (alts and can_text):
            return [], "not_assessed", f"no loaded detector / VLM pass can read '{chk['asset']}' (needs a sign model, OCR or the vision pass)"
        n = len(assets_by.get(chk["asset"], []))
        if can_text:
            for alt in alts:
                n += len([a for a in assets_by.get(alt, []) if a.attributes.get("text")])
        if n >= chk.get("min_count", 1):
            return [], "compliant", f"{n} found"
        f = self._mk_finding(rule, rm, 0.0, f"no {chk['asset'].replace('_', ' ')} detected over {rm.length_m:.0f} m", conf=0.55, end=rm.length_m)
        return [f], "non_compliant", "absent"

    def _chk_asset_requires(self, rule, chk, rm, assets_by):
        items = self._items(assets_by, chk["asset"], chk.get("min_conf", 0.0))
        if "asset_where" in chk:
            items = [a for a in items if a.attributes.get("where") == chk["asset_where"]]
        if not items:
            return [], "not_assessed", f"no {chk['asset']} observed"
        if "requires_speed_ge" in chk and (rm.posted_speed_kmph or rm.design_speed_kmph or 0) < chk["requires_speed_ge"]:
            return [], "not_applicable", "approach speed below threshold"
        req = list(chk.get("requires", []))
        req_all = list(chk.get("requires_all", []))
        if not self._can_detect(rm, *(req + req_all)):
            return [], "not_assessed", f"no loaded detector / VLM pass can observe {' / '.join(req + req_all)}"
        pool = [a for r in req for a in assets_by.get(r, [])]
        fs, assessed = [], 0
        for a in items:
            if "requires_metric" in chk:   # evaluated at the asset's own segment (not audit-wide max)
                k, v = next(iter(chk["requires_metric"].items()))
                seg = self._segment_at(rm, a.chainage_m)
                mv = seg.metrics.get(k) if seg else None
                if mv is None:
                    continue
                if mv < v:
                    continue
            assessed += 1
            lo, hi = a.chainage_m - chk.get("upstream_m", 50), a.chainage_m + chk.get("downstream_m", 0)
            ok_any = (not req) or any(lo <= b.chainage_m <= hi for b in pool)
            missing_all = [r for r in req_all if not any(lo <= b.chainage_m <= hi for b in assets_by.get(r, []))]
            if not ok_any or missing_all:
                need = " / ".join(r.replace("_", " ") for r in req) if not ok_any else ""
                need_all = ", ".join(r.replace("_", " ") for r in missing_all)
                what = " and ".join(x for x in (need, need_all) if x)
                obs = f"{a.asset.value.replace('_', ' ')} at Ch. {a.chainage_m:.0f} m without {what} within {chk.get('upstream_m', 50)} m upstream / {chk.get('downstream_m', 0)} m downstream"
                conf = min(0.75, a.confidence * 0.9)
                tags = ["needs_field_verification"]
                if lo < -1.0 or hi > rm.length_m + 1.0:
                    unseen = []
                    if lo < -1.0:
                        unseen.append(f"{-lo:.0f} m before the survey start")
                    if hi > rm.length_m + 1.0:
                        unseen.append(f"{hi - rm.length_m:.0f} m beyond the survey end")
                    obs += " (search window not fully surveyed: " + " and ".join(unseen) + " not seen - confirm on site)"
                    conf = min(conf, 0.55)
                    tags.append("window_beyond_survey")
                fs.append(self._mk_finding(rule, rm, a.chainage_m, obs, asset=a, conf=conf, extra_tags=tags))
        if assessed == 0:
            return [], ("not_applicable" if "requires_metric" in chk else "not_assessed"), "pre-condition not met at any instance"
        return fs, ("non_compliant" if fs else "compliant"), f"{len(fs)}/{assessed} lacking"

    def _chk_asset_forbidden_near(self, rule, chk, rm, assets_by):
        """Finding when `asset` has any of `near` within [-upstream_m, +downstream_m] (e.g. parking within 15 m of a junction)."""
        items = self._items(assets_by, chk["asset"], chk.get("min_conf", 0.0))
        if not items:
            return [], "not_assessed", f"no {chk['asset']} observed"
        near = list(chk["near"])
        if not self._can_detect(rm, *near):
            return [], "not_assessed", f"cannot observe {' / '.join(near)}"
        pool = [b for r in near for b in assets_by.get(r, [])]
        fs = []
        for a in items:
            lo, hi = a.chainage_m - chk.get("upstream_m", 15), a.chainage_m + chk.get("downstream_m", 15)
            hit = [b for b in pool if lo <= b.chainage_m <= hi]
            if hit:
                fs.append(self._mk_finding(rule, rm, a.chainage_m, f"{a.asset.value.replace('_', ' ')} at Ch. {a.chainage_m:.0f} m within {chk.get('upstream_m', 15)} m of {hit[0].asset.value.replace('_', ' ')} (Ch. {hit[0].chainage_m:.0f} m)", asset=a, conf=min(a.confidence, 0.8)))
        return fs, ("non_compliant" if fs else "compliant"), f"{len(fs)}/{len(items)}"

    def _chk_asset_requires_metric(self, rule, chk, rm, assets_by):
        items = self._items(assets_by, chk["asset"], chk.get("min_conf", 0.0))
        if not items:
            return [], "not_assessed", f"no {chk['asset']} observed"
        flag = chk.get("only_when_flag")
        fs, assessed = [], 0
        for a in items:
            seg = self._segment_at(rm, a.chainage_m)
            if seg is None or (flag and not seg.flags.get(flag)):
                continue
            val = seg.metrics.get(chk["metric"])
            if val is None:
                continue
            assessed += 1
            if not _cmp(val, chk["op"], chk["threshold"]):
                fs.append(self._mk_finding(rule, rm, a.chainage_m, f"{chk['metric']} = {val:.1f} at {a.asset.value.replace('_', ' ')} (required {chk['op']} {chk['threshold']})", asset=a, seg=seg, conf=0.6))
        if assessed == 0:
            return [], "not_assessed", "condition not met (e.g. daytime footage)"
        return fs, ("non_compliant" if fs else "compliant"), f"{len(fs)}/{assessed}"

    def _chk_segment_metric(self, rule, chk, rm, assets_by):
        thr = self._threshold(rule, chk["threshold"], rm)
        if "requires_count_zero" in chk and not self._can_detect(rm, chk["requires_count_zero"]):
            return [], "not_assessed", f"cannot observe '{chk['requires_count_zero']}' needed to qualify this check"
        fs, assessed, gated_by_count, gated_other = [], 0, 0, 0
        min_conf = float(chk.get("min_conf", 0.0))
        for seg in rm.segments:
            val = seg.metrics.get(chk["metric"])
            if val is None:
                continue
            if min_conf and seg.metric_conf.get(chk["metric"], 1.0) < min_conf:
                continue
            if not self._segment_gate(chk, seg, rm):
                if "requires_count_zero" in chk and seg.counts.get(chk["requires_count_zero"], 0) > 0:
                    gated_by_count += 1     # the facility the rule asks for exists here -> compliant segment
                else:
                    gated_other += 1
                continue
            assessed += 1
            if _cmp(val, chk["op"], thr, float(chk.get("tolerance", 0.0))):
                if chk["metric"] in _METRIC_PHRASES:
                    what, limit = _METRIC_PHRASES[chk["metric"]]
                    obs = f"{val:g} {what} at Ch. {seg.start_m:.0f}-{seg.end_m:.0f} m" + (f" ({limit} {thr:g})" if limit else "")
                    conf = 0.9
                else:
                    obs = f"{chk['metric'].replace('_', ' ')} = {val:.2f} in segment {seg.segment_id} (Ch. {seg.start_m:.0f}-{seg.end_m:.0f} m); limit {chk['op']} {thr}"
                    conf = 0.55
                fs.append(self._mk_finding(rule, rm, seg.start_m, obs, seg=seg, conf=conf, end=seg.end_m))
        if assessed == 0:
            if gated_by_count:
                return [], "compliant", f"{gated_by_count} segment(s) already have '{chk['requires_count_zero']}'"
            if gated_other:
                return [], "not_applicable", "pre-condition (traffic mix / footpath status) not met in any segment"
            return [], "not_assessed", f"metric {chk['metric']} not available"
        fs = self._merge_adjacent(fs)
        return fs, ("non_compliant" if fs else "compliant"), f"{len(fs)} segment group(s) of {assessed}"

    def _chk_segment_flag(self, rule, chk, rm, assets_by):
        fs, assessed = [], 0
        if "count_zero" in chk and not self._can_detect(rm, *chk["count_zero"]):
            return [], "not_assessed", f"cannot observe {' / '.join(chk['count_zero'])}"
        for seg in rm.segments:
            if seg.flags.get(chk["flag"]) != chk.get("equals", True):
                continue
            if not self._segment_gate(chk, seg, rm):
                continue
            assessed += 1
            bad = True
            obs_parts = [f"segment {seg.segment_id} (Ch. {seg.start_m:.0f}-{seg.end_m:.0f} m) flagged {chk['flag']}"]
            if "metric_lt" in chk:
                k, v = next(iter(chk["metric_lt"].items()))
                mv = seg.metrics.get(k)
                if mv is None:
                    assessed -= 1
                    continue
                bad = mv < v
                obs_parts.append(f"{k} = {mv:.2f} (< {v})")
            if "metric_gt" in chk:
                k, v = next(iter(chk["metric_gt"].items()))
                mv = seg.metrics.get(k)
                if mv is None:
                    assessed -= 1
                    continue
                bad = bad and mv > v
                obs_parts.append(f"{k} = {mv:.2f} (> {v})")
            if "count_zero" in chk:
                bad = bad and all(seg.counts.get(c, 0) == 0 for c in chk["count_zero"])
                obs_parts.append("none of: " + ", ".join(chk["count_zero"]))
            if bad:
                fs.append(self._mk_finding(rule, rm, seg.start_m, "; ".join(obs_parts), seg=seg, conf=0.5, end=seg.end_m))
        if assessed == 0:
            return [], "not_assessed", f"no segment with {chk['flag']} and the required metrics"
        fs = self._merge_adjacent(fs)
        return fs, ("non_compliant" if fs else "compliant"), f"{len(fs)} of {assessed}"

    def _chk_segment_requires_asset(self, rule, chk, rm, assets_by):
        thr = self._threshold(rule, chk["threshold"], rm)
        if not self._can_detect(rm, *chk["requires"]):
            return [], "not_assessed", f"cannot observe {' / '.join(chk['requires'])}"
        pool = [a for r in chk["requires"] for a in assets_by.get(r, [])]
        fs, assessed = [], 0
        for seg in rm.segments:
            val = seg.metrics.get(chk["metric"])
            if val is None:
                continue
            assessed += 1
            if _cmp(val, chk["op"], thr):
                w = chk.get("window_m", 150)
                if not any(seg.start_m - w <= b.chainage_m <= seg.end_m + w for b in pool):
                    if chk["metric"] == "curve_radius_m":
                        obs = f"curve radius ~{val:.0f} m (min {thr:.0f} m for {rm.design_speed_kmph:.0f} km/h) in {seg.segment_id} with no warning sign/chevron within {w} m"
                    else:
                        obs = (f"{chk['metric'].replace('_', ' ')} = {val:g} in {seg.segment_id} (Ch. {seg.start_m:.0f}-{seg.end_m:.0f} m) "
                               f"with no {' / '.join(r.replace('_', ' ') for r in chk['requires'])} within {w} m")
                    fs.append(self._mk_finding(rule, rm, seg.start_m, obs, seg=seg, conf=0.5 if chk["metric"] == "curve_radius_m" else 0.7, end=seg.end_m,
                                               extra_tags=["needs_field_verification"] if chk["metric"] == "curve_radius_m" else []))
        if assessed == 0:
            return [], "not_assessed", "no GPS-derived curvature"
        fs = self._merge_adjacent(fs)
        return fs, ("non_compliant" if fs else "compliant"), f"{len(fs)}"

    def _chk_spacing(self, rule, chk, rm, assets_by):
        if rm.length_m < chk.get("min_length_m", 400):
            return [], "not_assessed", "surveyed length too short"
        names = [chk["asset"], *chk.get("alt_assets", [])]
        if not self._can_detect(rm, *names):
            return [], "not_assessed", "asset class not observable"
        xs = sorted(a.chainage_m for n in names for a in assets_by.get(n, []))
        pts = [0.0, *xs, rm.length_m]
        fs = []
        for a, b in zip(pts, pts[1:]):
            if b - a > chk["max_gap_m"]:
                fs.append(self._mk_finding(rule, rm, a, f"no {' / '.join(n.replace('_', ' ') for n in names)} between Ch. {a:.0f} m and Ch. {b:.0f} m ({b - a:.0f} m gap > {chk['max_gap_m']} m)", conf=0.5, end=b, extra_tags=["needs_field_verification"]))
        return fs, ("non_compliant" if fs else "compliant"), f"{len(fs)} gap(s)"

    # ---- utils
    @staticmethod
    def _segment_at(rm: RoadModel, ch: float) -> Optional[Segment]:
        for s in rm.segments:
            if s.start_m <= ch <= s.end_m:
                return s
        return rm.segments[-1] if rm.segments else None

    @staticmethod
    def _merge_near(fs: List[Finding], within_m: float) -> List[Finding]:
        """Point findings of one rule within `within_m` of each other are one defect seen from several
        frames (a broken paver run, a tree pit), so they become one finding spanning the run, with the evidence of each."""
        if within_m <= 0 or len(fs) < 2:
            return fs
        pts = sorted((f for f in fs if f.chainage_end_m is None), key=lambda f: f.chainage_m)
        out = [f for f in fs if f.chainage_end_m is not None]
        groups: List[List[Finding]] = []
        for f in pts:
            g = groups[-1] if groups else None
            if g and f.chainage_m - g[-1].chainage_m <= within_m:   # side is not compared: a 1.5 m footpath has no meaningful left / right for a defect run
                g.append(f)
            else:
                groups.append([f])
        for g in groups:
            if len(g) == 1:
                out.append(g[0]); continue
            best = max(g, key=lambda f: (f.confidence, f.risk_score))
            best.chainage_end_m = g[-1].chainage_m if g[-1].chainage_m - g[0].chainage_m >= 1.0 else None
            best.chainage_m = g[0].chainage_m
            notes = [f.observed for f in g if f is not best]
            best.observed = (f"{best.observed} | {len(g)} instances between Ch. {g[0].chainage_m:.0f} and {g[-1].chainage_m:.0f} m"
                             + (" - " + "; ".join(n.split(" - ", 1)[1] for n in notes if " - " in n)[:300] if any(" - " in n for n in notes) else ""))
            seen = {(e.frame_index) for e in best.evidence}
            for f in g:
                for e in f.evidence:
                    if e.frame_index not in seen and len(best.evidence) < 4:
                        best.evidence.append(e); seen.add(e.frame_index)
            best.risk_score = max(f.risk_score for f in g)
            best.confidence = max(f.confidence for f in g)
            out.append(best)
        return out

    @staticmethod
    def _merge_adjacent(fs: List[Finding]) -> List[Finding]:
        if not fs:
            return fs
        fs.sort(key=lambda f: f.chainage_m)
        out = [fs[0]]
        for f in fs[1:]:
            last = out[-1]
            if last.chainage_end_m is not None and abs(f.chainage_m - last.chainage_end_m) < 1e-6:
                last.chainage_end_m = f.chainage_end_m
                last.observed += " | " + f.observed.split(";")[0]
                last.evidence.extend(f.evidence[:1])
                last.risk_score = max(last.risk_score, f.risk_score)
            else:
                out.append(f)
        return out
