"""Claude vision pass: an auditor-style checklist assessment of key frames (schema v2, Right-to-Walk aware).

Why: many IRC:SP:88 checklist items (footpath presence/width/obstruction, kerb ramps, tactile paving, sign condition,
barrier condition, encroachment, drainage, school zone, work zone, signal working) are semantic judgements that
classical CV and COCO detectors cannot make. A vision-language model does them well when given the checklist, the
standard values and a strict JSON schema. The pass is optional (needs ANTHROPIC_API_KEY) or can be fed from reviewed
JSON files (`--vlm-cache`). Outputs are fused as Detections / metrics with source=VLM.

Schema v2 keeps every v1 field (reviewed v1 files remain valid) and adds: footpath accessibility fields, kerb_ramps[],
footpath_obstructions[] with a `kind`, crossing{}, bollards{}, guardrail{}, drainage{}, bus_stop{}, property_access{},
work_zone{} and context additions (land_use, minor_road_junction, cycle_track, school_gate_visible).
"""
from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any, Dict, List, Optional

from ..schemas import AssetType, BBox, Detection, FrameRef, Source

log = logging.getLogger(__name__)

CHECKLIST_SCHEMA = {
    "footpath": {"present": "bool", "both_sides": "bool|null", "side_assessed": "left|right|both|null", "clear_width_m": "number|null",
                 "clear_width_at_narrowest_m": "number|null", "obstructed": "bool", "kerb_height_m": "number|null", "continuous": "bool",
                 "ends_here": "bool", "surface": "pavers|concrete|bitumen|tiles|earth|mixed|null", "surface_condition": "good|uneven|broken|null",
                 "surface_slippery": "bool|null", "ponding": "bool", "level_difference_mm": "number|null", "headroom_obstruction": "bool",
                 "tactile_guiding": "continuous|broken|absent|null", "tactile_warning_at_crossing": "bool|null", "commercial_frontage": "bool",
                 "lit_at_night": "bool|null", "pedestrians_forced_onto_carriageway": "bool"},
    "kerb_ramps": [{"location": "crossing|footpath_end|property_access|median|bus_stop", "slope_ok": "bool|null", "slope_pct": "number|null",
                    "width_m": "number|null", "tactile_warning": "bool", "flush_at_bottom": "bool|null",
                    "blocked_by": "none|parked_vehicle|bollard|guardrail|vendor|pole", "side": "left|right", "bbox": "[x1,y1,x2,y2] 0-1"}],
    "footpath_obstructions": [{"kind": "pole|tree|transformer|feeder_pillar|junction_box|utility_cabinet|open_electrical_box|signpost|bus_shelter|hoarding|parked_car|parked_two_wheeler|parked_auto|hawker|shop_extension|private_ramp|steps|permanent_stall|construction_material|debris|garbage|open_tree_pit|open_drain|raised_cover|sunken_cover|guardrail|other",
                               "residual_clear_width_m": "number|null", "bbox": "[x1,y1,x2,y2] 0-1", "note": "string"}],
    "carriageway": {"lanes_visible": "int", "lane_width_m": "number|null", "carriageway_width_m": "number|null", "divided": "bool",
                    "median_type": "raised|painted|barrier|none", "median_width_m": "number|null", "median_opening_visible": "bool",
                    "surface_condition": "good|fair|poor", "waterlogging": "bool", "edge_drop": "bool"},
    "markings": {"centre_line": "bool", "lane_lines": "bool", "edge_lines": "bool", "condition": "good|faded|absent", "zebra_crossing": "bool",
                 "zebra_condition": "good|faded|absent|null", "stop_line": "bool", "arrows": "bool"},
    "crossing": {"present": "bool", "type": "zebra|signalised|raised_table|refuge_only|informal|none", "zebra_condition": "good|faded|absent|null",
                 "studs": "bool|null", "blinker": "bool|null", "refuge_present": "bool", "refuge_width_m": "number|null", "refuge_kerb_cut": "bool|null",
                 "kerb_ramps_both_ends": "bool|null", "lit": "bool|null"},
    "signs": [{"type": "mandatory|cautionary|informatory|stop|give_way|speed_limit|pedestrian_crossing|speed_breaker|school|pedestrian_diversion|no_parking|hospital|other",
               "text": "string|null", "condition": "good|faded|damaged|obscured", "mounting_height_m": "number|null", "side": "left|right|overhead",
               "plate_size_m": "number|null"}],
    "signals": {"present": "bool", "working": "bool|null", "pedestrian_signal": "bool", "pedestrian_signal_working": "bool|null", "countdown": "bool", "audible": "bool|null"},
    "traffic_calming": {"speed_hump": "bool", "hump_marked": "bool|null", "hump_signed": "bool|null", "rumble_strip": "bool", "speed_table": "bool"},
    "bollards": {"present": "bool", "min_gap_m": "number|null", "height_m": "number|null", "reflective": "bool|null", "across_kerb_ramp": "bool|null"},
    "guardrail": {"present": "bool", "height_m": "number|null", "condition": "good|broken|informal_gap|blocks_ramp|null"},
    "roadside": {"crash_barrier": "bool", "barrier_condition": "good|damaged|blunt_end|null", "rigid_objects_near_edge": "bool", "trees_in_clear_zone": "bool",
                 "guardrail_pedestrian": "bool", "street_lights": "bool", "poles_on_footpath": "bool"},
    "drainage": {"open_drain_in_footpath": "bool", "cover_missing": "bool", "grating_present": "bool", "grating_slot_width_ok": "bool|null",
                 "grating_slots_parallel_to_travel": "bool|null", "manhole_flush": "bool|null"},
    "bus_stop": {"present": "bool", "shelter": "bool", "shelter_in_clear_width": "bool|null", "footpath_behind_shelter_m": "number|null", "boarding_kerb_ok": "bool|null"},
    "property_access": {"present": "bool", "footpath_continuous_across": "bool|null", "ramp_in_pedestrian_zone": "bool|null"},
    "work_zone": {"present": "bool", "signed": "bool|null", "trench_open": "bool", "trench_barricaded": "bool|null",
                  "pedestrian_route": "protected|unprotected|none|null", "route_width_m": "number|null", "diversion_sign": "bool|null", "night_lamps": "bool|null"},
    "context": {"intersection": "bool", "intersection_type": "signalised|roundabout|unsignalised|none", "minor_road_junction": "bool", "school_zone": "bool",
                "school_gate_visible": "bool", "hospital_zone": "bool", "bus_stop": "bool", "bus_bay": "bool", "work_zone": "bool", "work_zone_signed": "bool|null",
                "night": "bool", "lighting_adequate": "bool|null", "weather": "clear|rain|fog|dusk", "land_use": "residential|commercial|mixed|institutional|industrial|open|null",
                "cycle_track": "bool"},
    "hazards": [{"type": "pothole|open_manhole|debris|encroachment|parked_vehicle|wrong_side_vehicle|animal|hawker|construction|drain_uncovered|raised_cover|sunken_cover|other",
                 "severity": "low|medium|high|critical", "where": "carriageway|footpath|shoulder", "bbox": "[x1,y1,x2,y2] 0-1", "note": "string"}],
    "counts": {"pedestrians_on_carriageway": "int", "pedestrians_on_footpath": "int", "two_wheelers": "int", "cars": "int", "buses_trucks": "int", "autos": "int", "cyclists": "int", "animals": "int"},
    "auditor_notes": ["string"],
}

SYSTEM = """You are a certified Indian Road Safety Auditor (IRC:SP:88-2019) with accessibility expertise (Harmonised Guidelines for
Universal Accessibility 2021, RPwD Act 2016) examining one survey frame from a vehicle-mounted, hand-held or head-worn camera.
Assess only what is visible. Judge against Indian standards: footpath clear width >= 1.8 m (2.5 m commercial, 3.0 m at bus
stops) and height <= 150 mm (IRC:103); kerb ramp slope <= 1:12 (8.3 %) and width >= 1.2 m with a 300 mm tactile warning band;
continuous 300 mm tactile guiding strip; headroom >= 2.2 m; bollard clear gap 0.9-1.2 m; pedestrian refuge >= 1.5 m wide with a
kerb cut; drain grating slots <= 13 mm, covers flush (+/- 6 mm); works must keep a protected pedestrian route >= 1.2 m and fence
every trench; lane 3.5 m (IRC:86/73); zebra stripes 0.5 m (IRC:35); sign bottom 2.0-2.5 m in urban areas (IRC:67); hump 3.7 m x 0.1 m
with black/white bands and an advance sign (IRC:99); W-beam 0.71 m (IRC:119). Estimate metres using cues: lane width ~3.5 m,
car width ~1.8 m, motorcycle length ~2 m, kerb 0.15 m, paver 0.2-0.3 m, sign plate 0.6-0.9 m, adult height 1.65 m. In a WALK
survey the camera is on the footpath: report clear_width_at_narrowest_m of the strip directly ahead and list every object inside
it in footpath_obstructions with its kind. Return ONLY a JSON object following the schema exactly; use null when not assessable.
Never invent assets that are not visible. Bboxes are normalised [x1,y1,x2,y2] in 0-1."""


def _b64(path: str) -> str:
    with open(path, "rb") as f:
        return base64.standard_b64encode(f.read()).decode()


class ClaudeVisionAuditor:
    def __init__(self, model: str = "claude-fable-5-1", api_key: Optional[str] = None, max_tokens: int = 3000):
        import anthropic  # type: ignore
        self.client = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))
        self.model = model
        self.max_tokens = max_tokens

    def assess_frame(self, frame: FrameRef, road_class: str, survey_mode: str = "drive") -> Optional[Dict[str, Any]]:
        prompt = (f"Road class: {road_class}. Survey mode: {survey_mode.upper()}. Frame time {frame.t:.1f}s" +
                  (f", chainage {frame.chainage_m:.0f} m" if frame.chainage_m is not None else "") +
                  ".\nSchema:\n" + json.dumps(CHECKLIST_SCHEMA) + "\nRespond with JSON only.")
        try:
            msg = self.client.messages.create(
                model=self.model, max_tokens=self.max_tokens, system=SYSTEM,
                messages=[{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _b64(frame.path)}},
                    {"type": "text", "text": prompt}]}])
            txt = "".join(getattr(b, "text", "") for b in msg.content).strip()
            if txt.startswith("```"):
                txt = txt.strip("`")
                txt = txt[txt.find("{"):]
            return json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
        except Exception as e:
            log.warning("VLM frame %s failed: %s", frame.index, e)
            return None


# --------------------------------------------------------------------------------------------- conversion helpers
_SIGN_TYPES = {"mandatory": AssetType.SIGN_MANDATORY, "cautionary": AssetType.SIGN_CAUTIONARY, "informatory": AssetType.SIGN_INFORMATORY,
               "stop": AssetType.SIGN_STOP, "give_way": AssetType.SIGN_GIVE_WAY, "speed_limit": AssetType.SIGN_SPEED_LIMIT,
               "pedestrian_crossing": AssetType.SIGN_PEDESTRIAN_CROSSING, "speed_breaker": AssetType.SIGN_SPEED_BREAKER,
               "school": AssetType.SIGN_SCHOOL, "pedestrian_diversion": AssetType.SIGN_PEDESTRIAN_DIVERSION,
               "no_parking": AssetType.SIGN_MANDATORY, "hospital": AssetType.SIGN_CAUTIONARY}
_HAZARD_TYPES = {"pothole": AssetType.POTHOLE, "open_manhole": AssetType.OPEN_MANHOLE, "debris": AssetType.DEBRIS, "encroachment": AssetType.HAWKER_ENCROACHMENT,
                 "hawker": AssetType.HAWKER_ENCROACHMENT, "parked_vehicle": AssetType.PARKED_VEHICLE, "wrong_side_vehicle": AssetType.WRONG_SIDE_VEHICLE,
                 "animal": AssetType.ANIMAL, "construction": AssetType.CONSTRUCTION, "drain_uncovered": AssetType.DRAIN,
                 "raised_cover": AssetType.MANHOLE, "sunken_cover": AssetType.MANHOLE}
# obstruction kinds that are also tracked as their own asset (for agency-specific rules)
_KIND_ASSET = {"open_tree_pit": AssetType.TREE_PIT_OPEN, "open_drain": AssetType.DRAIN, "raised_cover": AssetType.MANHOLE, "sunken_cover": AssetType.MANHOLE,
               "construction_material": AssetType.DEBRIS, "debris": AssetType.DEBRIS, "garbage": AssetType.DEBRIS, "hawker": AssetType.HAWKER_ENCROACHMENT}
_SEV_CONF = {"critical": 0.75, "high": 0.7, "medium": 0.6, "low": 0.5}


def _nb(b, w, h) -> Optional[BBox]:
    try:
        x1, y1, x2, y2 = [float(v) for v in b]
        return BBox(x1=x1 * w, y1=y1 * h, x2=x2 * w, y2=y2 * h)
    except Exception:
        return None


def _d(j: Dict, *keys, default=None):
    cur: Any = j
    for k in keys:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(k)
        if cur is None:
            return default
    return cur


def vlm_to_detections(frame: FrameRef, j: Dict[str, Any], w: int, h: int) -> List[Detection]:
    """Convert a checklist JSON (v1 or v2) into Detections (for fusion) - discrete assets only."""
    out: List[Detection] = []

    def add(asset, label, conf=0.6, attrs=None, bbox=None):
        out.append(Detection(asset=asset, label=label, confidence=conf, bbox=bbox, frame_index=frame.index, frame_t=frame.t,
                             source=Source.VLM, attributes={k: v for k, v in (attrs or {}).items() if v is not None}))

    # signs
    for s in j.get("signs", []) or []:
        t = s.get("type", "other")
        add(_SIGN_TYPES.get(t, AssetType.SIGN_UNKNOWN), f"vlm_sign_{t}", 0.6,
            {"text": s.get("text"), "condition": s.get("condition"), "mounting_height_m": s.get("mounting_height_m"), "side": s.get("side"),
             "plate_size_m": s.get("plate_size_m")})
    # signals
    sg = j.get("signals", {}) or {}
    if sg.get("present"):
        add(AssetType.TRAFFIC_SIGNAL, "vlm_signal", 0.65, {"working": sg.get("working"), "countdown": sg.get("countdown"), "audible": sg.get("audible")})
        if sg.get("pedestrian_signal"):
            add(AssetType.PEDESTRIAN_SIGNAL, "vlm_ped_signal", 0.6, {"working": sg.get("pedestrian_signal_working"), "countdown": sg.get("countdown")})
    # calming
    tc = j.get("traffic_calming", {}) or {}
    if tc.get("speed_hump"):
        add(AssetType.SPEED_HUMP, "vlm_hump", 0.6, {"marked": tc.get("hump_marked"), "signed": tc.get("hump_signed")})
    if tc.get("speed_table"):
        add(AssetType.SPEED_TABLE, "vlm_speed_table", 0.55)
    if tc.get("rumble_strip"):
        add(AssetType.RUMBLE_STRIP, "vlm_rumble", 0.5)
    # markings / crossing
    mk = j.get("markings", {}) or {}
    cr = j.get("crossing", {}) or {}
    if mk.get("zebra_crossing") or cr.get("type") == "zebra" or (cr.get("present") and cr.get("type") in ("signalised", "raised_table")):
        add(AssetType.ZEBRA_CROSSING, "vlm_zebra", 0.6, {"condition": cr.get("zebra_condition") or mk.get("zebra_condition"), "studs": cr.get("studs"),
                                                          "lit": cr.get("lit"), "kerb_ramps_both_ends": cr.get("kerb_ramps_both_ends")})
    if cr.get("type") == "raised_table":
        add(AssetType.SPEED_TABLE, "vlm_raised_crossing", 0.6, {"at_crossing": True})
    if cr.get("refuge_present"):
        add(AssetType.REFUGE_ISLAND, "vlm_refuge", 0.6, {"width_m": cr.get("refuge_width_m"), "kerb_cut": cr.get("refuge_kerb_cut")})
    if mk.get("stop_line"):
        add(AssetType.STOP_LINE, "vlm_stop_line", 0.55)
    if mk.get("arrows"):
        add(AssetType.ARROW_MARKING, "vlm_arrow", 0.5)
    # kerb ramps
    for kr in j.get("kerb_ramps", []) or []:
        add(AssetType.KERB_RAMP, "vlm_kerb_ramp", 0.6, {"location": kr.get("location"), "slope_ok": kr.get("slope_ok"), "slope_pct": kr.get("slope_pct"),
                                                        "width_m": kr.get("width_m"), "tactile_warning": kr.get("tactile_warning"),
                                                        "flush_at_bottom": kr.get("flush_at_bottom"), "blocked_by": kr.get("blocked_by"), "side": kr.get("side")},
            _nb(kr.get("bbox"), w, h) if kr.get("bbox") else None)
    # footpath end / continuity
    fp = j.get("footpath", {}) or {}
    if fp.get("present") and (fp.get("ends_here") or fp.get("continuous") is False):
        add(AssetType.FOOTPATH_END, "vlm_footpath_end", 0.6, {"where": "footpath"})
    # footpath obstructions (v2) with kind
    for ob in j.get("footpath_obstructions", []) or []:
        kind = ob.get("kind", "other")
        attrs = {"kind": kind, "where": "footpath", "residual_clear_width_m": ob.get("residual_clear_width_m"), "note": ob.get("note")}
        bb = _nb(ob.get("bbox"), w, h) if ob.get("bbox") else None
        add(AssetType.FOOTPATH_OBSTRUCTION, f"vlm_obstruction_{kind}", 0.65, attrs, bb)
        if kind in _KIND_ASSET:
            add(_KIND_ASSET[kind], f"vlm_{kind}", 0.6, {"where": "footpath", "kind": kind, "note": ob.get("note")}, bb)
    # roadside
    rs = j.get("roadside", {}) or {}
    gr = j.get("guardrail", {}) or {}
    if rs.get("crash_barrier"):
        add(AssetType.CRASH_BARRIER, "vlm_barrier", 0.6, {"condition": rs.get("barrier_condition")})
    if rs.get("guardrail_pedestrian") or gr.get("present"):
        add(AssetType.GUARDRAIL, "vlm_guardrail", 0.55, {"height_m": gr.get("height_m"), "condition": gr.get("condition")})
    if rs.get("street_lights"):
        add(AssetType.STREET_LIGHT, "vlm_streetlight", 0.5)
    if rs.get("poles_on_footpath"):
        add(AssetType.FOOTPATH_OBSTRUCTION, "vlm_pole_on_footpath", 0.6, {"kind": "pole", "where": "footpath", "note": "pole / post inside footpath clear width"})
    bo = j.get("bollards", {}) or {}
    if bo.get("present"):
        add(AssetType.BOLLARD, "vlm_bollard", 0.6, {"gap_m": bo.get("min_gap_m"), "height_m": bo.get("height_m"), "reflective": bo.get("reflective"),
                                                    "across_kerb_ramp": bo.get("across_kerb_ramp")})
    # drainage
    dr = j.get("drainage", {}) or {}
    if dr.get("open_drain_in_footpath") or dr.get("cover_missing"):
        add(AssetType.DRAIN, "vlm_open_drain", 0.65, {"where": "footpath", "covered": False})
    if dr.get("grating_present"):
        add(AssetType.DRAIN_GRATING, "vlm_grating", 0.6, {"slot_width_ok": dr.get("grating_slot_width_ok"), "slots_parallel_to_travel": dr.get("grating_slots_parallel_to_travel")})
    if dr.get("manhole_flush") is not None:
        add(AssetType.MANHOLE, "vlm_manhole", 0.6, {"flush": dr.get("manhole_flush")})
    # context assets
    cx = j.get("context", {}) or {}
    bs = j.get("bus_stop", {}) or {}
    if cx.get("school_zone") or cx.get("school_gate_visible"):
        add(AssetType.SCHOOL_ZONE, "vlm_school_zone", 0.6)
    if cx.get("work_zone") or _d(j, "work_zone", "present"):
        wz = j.get("work_zone", {}) or {}
        add(AssetType.WORK_ZONE, "vlm_work_zone", 0.6, {"signed": wz.get("signed", cx.get("work_zone_signed")), "pedestrian_route": wz.get("pedestrian_route"),
                                                        "route_width_m": wz.get("route_width_m"), "night_lamps": wz.get("night_lamps"), "diversion_sign": wz.get("diversion_sign")})
        if wz.get("trench_open"):
            add(AssetType.CONSTRUCTION, "vlm_trench", 0.7, {"barricaded": wz.get("trench_barricaded"), "where": "footpath", "note": "open trench"})
    if cx.get("bus_stop") or bs.get("present"):
        add(AssetType.BUS_STOP, "vlm_bus_stop", 0.55, {"shelter": bs.get("shelter"), "shelter_in_clear_width": bs.get("shelter_in_clear_width"),
                                                       "footpath_behind_shelter_m": bs.get("footpath_behind_shelter_m"), "boarding_kerb_ok": bs.get("boarding_kerb_ok")})
    if cx.get("bus_bay"):
        add(AssetType.BUS_BAY, "vlm_bus_bay", 0.55)
    if cx.get("intersection"):
        add(AssetType.INTERSECTION, "vlm_intersection", 0.6, {"type": cx.get("intersection_type")})
        if cx.get("minor_road_junction") or cx.get("intersection_type") == "unsignalised":
            add(AssetType.SIDE_ROAD_JUNCTION, "vlm_side_road", 0.55)
    if cx.get("intersection_type") == "roundabout":
        add(AssetType.ROUNDABOUT, "vlm_roundabout", 0.6)
    if cx.get("cycle_track"):
        add(AssetType.CYCLE_TRACK, "vlm_cycle_track", 0.55)
    pa = j.get("property_access", {}) or {}
    if pa.get("present"):
        add(AssetType.PROPERTY_ACCESS, "vlm_property_access", 0.6, {"footpath_continuous": pa.get("footpath_continuous_across"), "ramp_in_pedestrian_zone": pa.get("ramp_in_pedestrian_zone")})
    cw = j.get("carriageway", {}) or {}
    if cw.get("median_opening_visible"):
        add(AssetType.MEDIAN_OPENING, "vlm_median_opening", 0.55)
    if cw.get("median_type") in ("raised", "barrier"):
        add(AssetType.MEDIAN, "vlm_median", 0.55, {"type": cw.get("median_type"), "width_m": cw.get("median_width_m")})
    if cw.get("waterlogging"):
        add(AssetType.WATERLOGGING, "vlm_waterlogging", 0.6, {"where": "carriageway"})
    if fp.get("ponding"):
        add(AssetType.WATERLOGGING, "vlm_footpath_ponding", 0.6, {"where": "footpath"})
    if fp.get("surface_slippery"):
        add(AssetType.FOOTPATH_SLIPPERY, "vlm_footpath_slippery", 0.55, {"where": "footpath"})
    # hazards (v1 style list)
    for hz in j.get("hazards", []) or []:
        t = hz.get("type")
        a = _HAZARD_TYPES.get(t, AssetType.UNKNOWN)
        where = hz.get("where")
        bb = _nb(hz.get("bbox"), w, h) if hz.get("bbox") else None
        conf = _SEV_CONF.get(hz.get("severity"), 0.55)
        attrs = {"where": where, "note": hz.get("note"), "vlm_severity": hz.get("severity"), "kind": t}
        if where == "footpath" and (a == AssetType.UNKNOWN or a == AssetType.PARKED_VEHICLE):
            kind = {"parked_vehicle": "parked_vehicle"}.get(t, "other")
            add(AssetType.FOOTPATH_OBSTRUCTION, f"vlm_{t}", conf, {**attrs, "kind": kind}, bb)
            continue
        if a == AssetType.UNKNOWN:
            continue
        if a == AssetType.MANHOLE:
            attrs["flush"] = False
        if a == AssetType.CONSTRUCTION:
            attrs.setdefault("barricaded", _d(j, "work_zone", "trench_barricaded"))
        add(a, f"vlm_{t}", conf, attrs, bb)
    return out


def vlm_to_metrics(j: Dict[str, Any]) -> Dict[str, float]:
    """Per-frame scalar metrics (prefixed vlm_) merged into segment metrics by the road model (prefix stripped there)."""
    m: Dict[str, float] = {}
    fp = j.get("footpath", {}) or {}
    if fp.get("present") is not None:
        m["vlm_footpath_present"] = 1.0 if fp["present"] else 0.0
        if fp.get("clear_width_m") is not None:
            m["vlm_footpath_width_m"] = float(fp["clear_width_m"])
        if fp.get("clear_width_at_narrowest_m") is not None:
            m["vlm_footpath_width_narrowest_m"] = float(fp["clear_width_at_narrowest_m"])
        if fp.get("obstructed") is not None:
            m["vlm_footpath_obstructed"] = 1.0 if fp["obstructed"] else 0.0
        if fp.get("kerb_height_m") is not None:
            m["vlm_kerb_height_m"] = float(fp["kerb_height_m"])
        if fp.get("continuous") is not None:
            m["vlm_footpath_continuous"] = 1.0 if fp["continuous"] else 0.0
        if fp.get("both_sides") is not None:
            m["vlm_footpath_both_sides"] = 1.0 if fp["both_sides"] else 0.0
        tg = fp.get("tactile_guiding")
        if tg in ("continuous", "broken", "absent"):
            m["vlm_tactile_guiding_present"] = {"continuous": 1.0, "broken": 0.5, "absent": 0.0}[tg]
            m["vlm_tactile_guiding_broken"] = 1.0 if tg == "broken" else 0.0
        if fp.get("headroom_obstruction") is not None:
            m["vlm_footpath_headroom_ok"] = 0.0 if fp["headroom_obstruction"] else 1.0
        if fp.get("commercial_frontage") is not None:
            m["vlm_commercial_frontage"] = 1.0 if fp["commercial_frontage"] else 0.0
        if fp.get("lit_at_night") is not None:
            m["vlm_footpath_luma"] = 100.0 if fp["lit_at_night"] else 0.0
        if fp.get("level_difference_mm") is not None:
            m["vlm_footpath_level_difference_mm"] = float(fp["level_difference_mm"])
        if fp.get("pedestrians_forced_onto_carriageway"):
            m["vlm_pedestrians_forced"] = 1.0
    cw = j.get("carriageway", {}) or {}
    if cw.get("lane_width_m") is not None:
        m["vlm_lane_width_vlm_m"] = float(cw["lane_width_m"])
    if cw.get("carriageway_width_m") is not None:
        m["vlm_carriageway_width_vlm_m"] = float(cw["carriageway_width_m"])
    if cw.get("median_width_m") is not None:
        m["vlm_median_width_m"] = float(cw["median_width_m"])
    cx = j.get("context", {}) or {}
    if cx.get("intersection") is not None:
        m["vlm_intersection_present"] = 1.0 if cx["intersection"] else 0.0
    if cx.get("lighting_adequate") is not None:
        m["vlm_lighting_adequate"] = 1.0 if cx["lighting_adequate"] else 0.0
    if cx.get("land_use") == "commercial" or cx.get("land_use") == "mixed":
        m.setdefault("vlm_commercial_frontage", 1.0)
    c = j.get("counts", {}) or {}
    for k in ("pedestrians_on_carriageway", "pedestrians_on_footpath", "two_wheelers", "cars", "cyclists", "animals", "autos"):
        if c.get(k) is not None:
            m[f"vlm_{k}"] = float(c[k])
    mk = j.get("markings", {}) or {}
    if mk.get("condition"):
        m["vlm_markings_faded"] = 1.0 if mk["condition"] in ("faded", "absent") else 0.0
    return m
