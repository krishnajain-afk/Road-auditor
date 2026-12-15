"""Rule-engine v2 semantics, Right-to-Walk rule base integrity, vision schema v2 conversion, and code-review regressions."""
import json
import math
from pathlib import Path

import numpy as np
import pytest

from cfi_road_auditor.ingest.gps import FrameRef, GeoPoint, fill_missing_chainage, parse_nmea, sync_track_to_frames
from cfi_road_auditor.perception.fusion import fuse
from cfi_road_auditor.roadmodel import build_road_model
from cfi_road_auditor.rules.engine import RuleEngine, evaluate_checklist, load_checklist, load_rules
from cfi_road_auditor.schemas import (Asset, AssetType, BBox, CameraModel, Detection, MediaMeta, RoadClass, RoadModel, Segment,
                                      Severity, Source, Terrain)
from cfi_road_auditor.vlm.claude_vision import CHECKLIST_SCHEMA, vlm_to_detections, vlm_to_metrics

ASSET_VALUES = {a.value for a in AssetType}


def _rm(length=600.0, **ctx):
    rm = RoadModel(road_class=RoadClass.URBAN_ARTERIAL, length_m=length, context=ctx)
    rm.segments = [Segment(segment_id=f"S{i + 1:03d}", start_m=i * 50.0, end_m=min(length, (i + 1) * 50.0)) for i in range(int(math.ceil(length / 50.0)))]
    return rm


def _asset(a, ch, conf=0.9, **attrs):
    return Asset(asset_id="x", asset=a, chainage_m=ch, confidence=conf, attributes=attrs)


# ---------------------------------------------------------------- rule DB integrity
def test_rule_db_loads_without_duplicates_and_checklist_resolves():
    db = load_rules()
    ids = [r["id"] for r in db["rules"]]
    assert len(ids) == len(set(ids)) and len(ids) >= 100
    cl = load_checklist()
    refs = {rid for s in cl["sections"] for it in s["items"] for rid in it["rules"]}
    assert refs <= set(ids)
    assert sum(len(s["items"]) for s in cl["sections"]) == 66


def test_every_rule_asset_name_is_a_real_asset_type():
    db = load_rules()
    bad = []
    for r in db["rules"]:
        chk = r["check"]
        names = [chk.get("asset")] + list(chk.get("requires", [])) + list(chk.get("requires_all", [])) + list(chk.get("alt_assets", [])) \
            + list(chk.get("count_zero", [])) + list(chk.get("near", [])) + ([chk["requires_count_zero"]] if "requires_count_zero" in chk else [])
        for n in names:
            if n and n not in ASSET_VALUES:
                bad.append((r["id"], n))
    assert not bad, bad


def test_all_rules_evaluate_without_engine_errors_on_empty_model():
    rm = _rm(capabilities={"pothole": True})   # one irrelevant capability so gating is active
    f, c = RuleEngine().evaluate(rm)
    assert not [x for x in c if x.detail.startswith("engine error")]
    assert f == []


# ---------------------------------------------------------------- engine semantics
def test_requires_all_and_or_logic():
    rm = _rm(capabilities={"school_zone": True, "speed_table": True, "speed_hump": True, "rumble_strip": True, "sign_school": True, "zebra_crossing": True})
    rm.assets = [_asset(AssetType.SCHOOL_ZONE, 200), _asset(AssetType.ZEBRA_CROSSING, 210)]
    f, c = RuleEngine().evaluate(rm)
    st = {x.rule_id: x.status for x in c}
    assert st["TC-004"] == "compliant"        # crossing present (OR)
    assert st["TC-005"] == "non_compliant"    # no school sign
    assert st["TC-003"] == "non_compliant"    # no calming
    eng = RuleEngine({"meta": {"class_groups": {"urban": ["urban_arterial"]}}, "rules": [{
        "id": "T-1", "category": "general", "title": "t", "standard_ref": "s", "requirement": "r", "recommendation": "x",
        "check": {"type": "asset_requires", "asset": "school_zone", "requires_all": ["sign_school", "speed_table"], "upstream_m": 100, "downstream_m": 100}}]})
    rm.assets.append(_asset(AssetType.SIGN_SCHOOL, 150))
    f, c = eng.evaluate(rm)
    assert c[0].status == "non_compliant" and "speed table" in f[0].observed


def test_spacing_alt_assets_and_forbidden_near_and_asset_size_and_land_use():
    rules = {"meta": {"class_groups": {"urban": ["urban_arterial"]}}, "rules": [
        {"id": "S-1", "category": "pedestrian", "title": "spacing", "standard_ref": "s", "requirement": "r", "recommendation": "x",
         "check": {"type": "spacing", "asset": "zebra_crossing", "alt_assets": ["pedestrian_signal"], "max_gap_m": 300, "min_length_m": 400}},
        {"id": "F-1", "category": "parking", "title": "near", "standard_ref": "s", "requirement": "r", "recommendation": "x",
         "check": {"type": "asset_forbidden_near", "asset": "parked_vehicle", "near": ["zebra_crossing"], "upstream_m": 15, "downstream_m": 15}},
        {"id": "Z-1", "category": "pavement", "title": "size", "standard_ref": "s", "requirement": "r", "recommendation": "x",
         "check": {"type": "asset_size", "asset": "pothole", "dim": "width", "op": ">", "threshold": 0.45}},
        {"id": "L-1", "category": "pedestrian", "title": "landuse", "standard_ref": "s", "requirement": "r", "recommendation": "x",
         "check": {"type": "segment_metric", "metric": "footpath_width_m", "op": "<", "threshold": {"land_use": {"commercial": 2.5, "default": 1.8}}}},
    ]}
    rm = _rm(900, capabilities={"zebra_crossing": True, "pedestrian_signal": True, "parked_vehicle": True, "pothole": True}, land_use="commercial")
    rm.assets = [_asset(AssetType.ZEBRA_CROSSING, 100), _asset(AssetType.PEDESTRIAN_SIGNAL, 380), _asset(AssetType.PARKED_VEHICLE, 110),
                 Asset(asset_id="p", asset=AssetType.POTHOLE, chainage_m=50, confidence=0.9, size_m=(0.6, 0.4))]
    for s in rm.segments:
        s.metrics["footpath_width_m"] = 2.0
    f, c = RuleEngine(rules).evaluate(rm)
    st = {x.rule_id: (x.status, x.n_findings) for x in c}
    assert st["S-1"] == ("non_compliant", 1)      # one gap 380 -> 900 only; signal reset the first gap
    assert st["F-1"] == ("non_compliant", 1)
    assert st["Z-1"] == ("non_compliant", 1)
    assert st["L-1"][0] == "non_compliant"        # 2.0 < 2.5 commercial


def test_requires_metric_uses_the_assets_own_segment():
    rm = _rm(200, capabilities={"zebra_crossing": True, "refuge_island": True, "median": True})
    rm.segments[0].metrics["carriageway_width_m"] = 7.0      # crossing here on a 7 m road
    rm.segments[3].metrics["carriageway_width_m"] = 14.0     # wide elsewhere
    rm.assets = [_asset(AssetType.ZEBRA_CROSSING, 20)]
    f, c = RuleEngine().evaluate(rm)
    assert {x.rule_id: x.status for x in c}["PED-006"] == "not_applicable"


def test_sgn005_not_assessed_without_text_capability():
    rm = _rm(1500, capabilities={"sign_mandatory": True, "sign_stop": True}, vlm_used=False)
    rm.assets = [_asset(AssetType.SIGN_MANDATORY, 300)]
    f, c = RuleEngine().evaluate(rm)
    assert {x.rule_id: x.status for x in c}["SGN-005"] == "not_assessed"
    rm2 = _rm(1500, capabilities={"sign_mandatory": True, "sign_speed_limit": True})
    rm2.assets = [_asset(AssetType.SIGN_MANDATORY, 300, text="40")]
    f, c = RuleEngine().evaluate(rm2)
    assert {x.rule_id: x.status for x in c}["SGN-005"] == "compliant"


def test_requires_count_zero_honours_capabilities():
    rm = _rm(100, capabilities={"pedestrian": True, "cyclist": True})     # no cycle_track observer
    rm.segments[0].metrics["cyclist_per_frame"] = 1.0
    f, c = RuleEngine().evaluate(rm)
    assert {x.rule_id: x.status for x in c}["NMT-001"] == "not_assessed"
    rm.context["capabilities"]["cycle_track"] = True
    rm.segments[0].counts["cycle_track"] = 1
    f, c = RuleEngine().evaluate(rm)
    assert {x.rule_id: x.status for x in c}["NMT-001"] == "compliant"


def test_finding_ids_numbered_after_merge_without_gaps():
    rm = _rm(200, capabilities={})
    for s in rm.segments:
        s.metrics["lane_width_m"] = 2.5
    f, c = RuleEngine().evaluate(rm)
    xs = sorted(x.finding_id for x in f if x.rule_id == "XS-001")
    assert xs and xs[0].endswith("-XS-01")


def test_checklist_not_applicable_rollup():
    from cfi_road_auditor.schemas import ComplianceItem
    items = [ComplianceItem(rule_id="PED-005", category="pedestrian", title="t", standard_ref="s", status="not_applicable")]
    cl = evaluate_checklist(items)
    it = next(x for x in cl if x.n == 42)
    assert it.status in ("not_applicable", "partially_assessed", "not_assessed", "manual")


# ---------------------------------------------------------------- code-review regressions
def test_nmea_hemisphere_sign(tmp_path):
    p = tmp_path / "t.nmea"
    p.write_text("$GPRMC,123519,A,3352.123,S,15112.456,W,022.4,084.4,230394,003.1,W*6A\n")
    pts = parse_nmea(str(p))
    assert pts and pts[0][1] == pytest.approx(-33.86872, abs=1e-4) and pts[0][2] == pytest.approx(-151.2076, abs=1e-4)


def test_track_video_misalignment_is_realigned_and_partial():
    frames = [FrameRef(index=i, t=float(i), path="x") for i in range(120)]
    track = [GeoPoint(lat=18.5 + i * 1e-5, lon=73.8, t=120.0 + i) for i in range(60)]
    info = sync_track_to_frames(frames, track, media_duration_s=120.0)
    assert info["realigned"] and 0 < info["coverage"] < 1
    n = fill_missing_chainage(frames, 4.5)
    assert n > 0 and all(f.chainage_m is not None for f in frames)
    ch = [f.chainage_m for f in frames]
    assert all(b >= a - 1e-6 for a, b in zip(ch, ch[1:]))


def test_segmentation_exact_multiple_has_no_zero_length_segment():
    cam = CameraModel(width_px=100, height_px=100, fx=100, fy=100, cx=50, cy=50)
    media = MediaMeta(path="x", kind="video", width=100, height=100)
    frames = [FrameRef(index=i, t=float(i), path="x", chainage_m=25.0 * i) for i in range(5)]   # 0..100
    rm = build_road_model(media, frames, [], cam, [], [], {}, {}, RoadClass.URBAN_LOCAL, Terrain.PLAIN, None, None, 50.0, {})
    assert len(rm.segments) == 2 and rm.segments[-1].end_m == 100.0
    assert all(s.end_m > s.start_m for s in rm.segments)
    assert sorted(i for s in rm.segments for i in s.frame_indices) == [0, 1, 2, 3, 4]


def test_boolean_attributes_fuse_by_safety_vote():
    cam = CameraModel(width_px=1280, height_px=720, fx=900, fy=900, cx=640, cy=360, pitch_deg=3)
    fr = FrameRef(index=0, t=0.0, path="x", chainage_m=0.0)
    ds = [Detection(asset=AssetType.SPEED_HUMP, label="a", confidence=0.6, bbox=BBox(x1=500, y1=500, x2=800, y2=560), frame_index=0, frame_t=0,
                    source=Source.CLASSICAL, attributes={"marked": True, "forward_m": 10.0}),
          Detection(asset=AssetType.SPEED_HUMP, label="b", confidence=0.6, bbox=None, frame_index=0, frame_t=0, source=Source.VLM,
                    attributes={"marked": False, "forward_m": 10.0})]
    assets = fuse(ds, {0: fr}, cam)
    hump = next(a for a in assets if a.asset == AssetType.SPEED_HUMP)
    assert hump.attributes["marked"] is False


def test_vlm_counts_drive_pedestrian_metric_without_coco():
    from cfi_road_auditor.pipeline import _promote_vlm_metrics
    cam = CameraModel(width_px=100, height_px=100, fx=100, fy=100, cx=50, cy=50)
    media = MediaMeta(path="x", kind="video", width=100, height=100)
    frames = [FrameRef(index=i, t=float(i), path="x", chainage_m=10.0 * i) for i in range(4)]
    fm = {i: {"vlm_footpath_present": 0.0, "vlm_pedestrians_on_carriageway": 3.0} for i in range(4)}
    ctx = {"capabilities": {"zebra_crossing": True}}   # classical only: no pedestrian detector
    rm = build_road_model(media, frames, [], cam, [], [], fm, {i: {} for i in range(4)}, RoadClass.URBAN_ARTERIAL, Terrain.PLAIN, None, None, 50.0, ctx)
    _promote_vlm_metrics(rm)
    seg = rm.segments[0]
    assert "pedestrian_per_frame" in seg.metrics and seg.metrics["pedestrian_per_frame"] == 3.0
    rm.context["capabilities"].update({"footpath_obstruction": True})
    f, c = RuleEngine().evaluate(rm)
    assert {x.rule_id: x.status for x in c}["PED-001"] == "non_compliant"


# ---------------------------------------------------------------- vision schema v2
V2 = {
    "footpath": {"present": True, "both_sides": False, "clear_width_m": 2.1, "clear_width_at_narrowest_m": 1.1, "obstructed": True, "kerb_height_m": 0.2,
                 "continuous": False, "ends_here": True, "tactile_guiding": "broken", "headroom_obstruction": True, "commercial_frontage": True, "ponding": True,
                 "lit_at_night": None, "pedestrians_forced_onto_carriageway": True},
    "kerb_ramps": [{"location": "crossing", "slope_ok": False, "width_m": 0.8, "tactile_warning": False, "blocked_by": "none", "side": "left", "bbox": [0.1, 0.6, 0.3, 0.8]}],
    "footpath_obstructions": [{"kind": "transformer", "residual_clear_width_m": 0.8, "bbox": [0.5, 0.4, 0.7, 0.9], "note": "DISCOM transformer"},
                              {"kind": "parked_two_wheeler", "residual_clear_width_m": 1.0, "bbox": [0.2, 0.5, 0.4, 0.8], "note": "scooter"},
                              {"kind": "open_tree_pit", "bbox": [0.6, 0.7, 0.8, 0.9], "note": "pit"}],
    "crossing": {"present": True, "type": "zebra", "zebra_condition": "faded", "refuge_present": True, "refuge_width_m": 1.0, "refuge_kerb_cut": False},
    "signals": {"present": True, "working": True, "pedestrian_signal": True, "pedestrian_signal_working": False, "countdown": False},
    "bollards": {"present": True, "min_gap_m": 0.6, "reflective": False},
    "guardrail": {"present": True, "height_m": 0.7, "condition": "broken"},
    "drainage": {"open_drain_in_footpath": False, "cover_missing": False, "grating_present": True, "grating_slot_width_ok": False, "grating_slots_parallel_to_travel": True, "manhole_flush": False},
    "bus_stop": {"present": True, "shelter": True, "shelter_in_clear_width": True},
    "property_access": {"present": True, "footpath_continuous_across": False},
    "work_zone": {"present": True, "signed": False, "trench_open": True, "trench_barricaded": False, "pedestrian_route": "none"},
    "context": {"intersection": True, "intersection_type": "unsignalised", "minor_road_junction": True, "school_zone": True, "land_use": "commercial", "cycle_track": False},
    "hazards": [], "counts": {"pedestrians_on_carriageway": 2},
}


def test_v2_schema_converts_to_assets_and_metrics_and_rules_fire():
    fr = FrameRef(index=0, t=0.0, path="x", chainage_m=100.0)
    dets = vlm_to_detections(fr, V2, 1000, 1000)
    types = {d.asset for d in dets}
    for t in (AssetType.KERB_RAMP, AssetType.FOOTPATH_END, AssetType.FOOTPATH_OBSTRUCTION, AssetType.TREE_PIT_OPEN, AssetType.REFUGE_ISLAND,
              AssetType.PEDESTRIAN_SIGNAL, AssetType.BOLLARD, AssetType.GUARDRAIL, AssetType.DRAIN_GRATING, AssetType.MANHOLE, AssetType.BUS_STOP,
              AssetType.PROPERTY_ACCESS, AssetType.WORK_ZONE, AssetType.CONSTRUCTION, AssetType.SIDE_ROAD_JUNCTION, AssetType.SCHOOL_ZONE, AssetType.ZEBRA_CROSSING):
        assert t in types, t
    kinds = {d.attributes.get("kind") for d in dets if d.asset == AssetType.FOOTPATH_OBSTRUCTION}
    assert {"transformer", "parked_two_wheeler", "open_tree_pit"} <= kinds
    m = vlm_to_metrics(V2)
    assert m["vlm_footpath_continuous"] == 0.0 and m["vlm_footpath_both_sides"] == 0.0 and m["vlm_tactile_guiding_broken"] == 1.0
    assert m["vlm_footpath_headroom_ok"] == 0.0 and m["vlm_commercial_frontage"] == 1.0
    # run the rule engine on a model built from these detections
    cam = CameraModel(width_px=1000, height_px=1000, fx=900, fy=900, cx=500, cy=500, pitch_deg=12, height_m=1.55)
    media = MediaMeta(path="x", kind="video", width=1000, height=1000)
    frames = [FrameRef(index=i, t=float(i), path="x", chainage_m=100.0 + i) for i in range(1)]
    for d in dets:
        d.chainage_m = 100.0
    assets = fuse(dets, {0: frames[0]}, cam, survey_mode="walk")
    fm = {0: {f"{k}": v for k, v in m.items()}}
    ctx = {"capabilities": {a.value: True for a in AssetType}, "survey_mode": "walk", "vlm_used": True}
    rm = build_road_model(media, frames, [], cam, dets, assets, fm, {0: {}}, RoadClass.URBAN_ARTERIAL, Terrain.PLAIN, None, None, 50.0, ctx)
    from cfi_road_auditor.pipeline import _promote_vlm_metrics
    _promote_vlm_metrics(rm)
    f, c = RuleEngine().evaluate(rm)
    fired = {x.rule_id for x in f}
    for rid in ("PED-016", "PED-017", "PED-018", "PED-020", "PED-021", "PED-022", "PED-023", "PED-024", "PED-025", "PED-026", "PED-027", "PED-029",
                "PED-030", "PED-031", "PED-032", "PED-033", "PED-036", "PRK-003", "BUS-003", "MRK-008", "DRN-002", "DRN-003", "PAV-008", "WZ-003", "WZ-004", "PED-038", "PED-009"):
        assert rid in fired, (rid, sorted(fired))


def test_v1_reviewed_fixture_still_converts():
    p = sorted(Path("data/reviews/survey1").glob("*.json"))[0]
    j = json.loads(p.read_text(encoding="utf-8"))
    fr = FrameRef(index=0, t=0.0, path="x")
    assert vlm_to_detections(fr, j, 1000, 1000)
    assert "vlm_footpath_present" in vlm_to_metrics(j)
    json.dumps(CHECKLIST_SCHEMA)


def test_near_merge_and_readable_attr_phrase():
    """Three footpath defects 1 m apart on the same side become one finding spanning the run, with readable wording."""
    from cfi_road_auditor.schemas import Asset, AssetType, RoadClass, RoadModel, Segment
    from cfi_road_auditor.rules.engine import RuleEngine
    rm = RoadModel(road_class=RoadClass.URBAN_ARTERIAL, length_m=100)
    rm.context["survey_mode"] = "walk"
    rm.segments = [Segment(segment_id="S001", start_m=0, end_m=100, metrics={})]
    rm.assets = [Asset(asset_id=f"A{i}", asset=AssetType.POTHOLE, chainage_m=40 + i, side="left", confidence=0.8,
                       attributes={"where": "footpath", "note": "broken pavers"}) for i in range(3)]
    rm.assets.append(Asset(asset_id="B1", asset=AssetType.POTHOLE, chainage_m=70, side="left", confidence=0.8, attributes={"where": "footpath"}))
    f, _ = RuleEngine().evaluate(rm)
    ped = [x for x in f if x.rule_id == "PED-011"]
    assert len(ped) == 2
    run = next(x for x in ped if x.chainage_m == 40)
    assert run.chainage_end_m == 42 and "3 instances" in run.observed
    assert "required ==" not in run.observed and "located on the footpath" in run.observed


def test_requires_window_beyond_survey_is_flagged():
    from cfi_road_auditor.schemas import Asset, AssetType, RoadClass, RoadModel, Segment
    from cfi_road_auditor.rules.engine import RuleEngine
    rm = RoadModel(road_class=RoadClass.URBAN_ARTERIAL, length_m=80)
    rm.context["survey_mode"] = "walk"; rm.context["vlm_used"] = True
    rm.segments = [Segment(segment_id="S001", start_m=0, end_m=80, metrics={})]
    rm.assets = [Asset(asset_id="W", asset=AssetType.WORK_ZONE, chainage_m=50, confidence=0.9, attributes={})]
    f, _ = RuleEngine().evaluate(rm)
    wz = next(x for x in f if x.rule_id == "WZ-001")
    assert "window_beyond_survey" in wz.tags and wz.confidence <= 0.55 and "before the survey start" in wz.observed


def test_single_frame_without_vision_pass_is_not_rated():
    from cfi_road_auditor.schemas import RoadClass, RoadModel
    from cfi_road_auditor.rules.engine import RuleEngine
    from cfi_road_auditor.scoring.risk import summarise
    rm = RoadModel(road_class=RoadClass.URBAN_ARTERIAL, length_m=0)
    rm.context["capabilities"] = {"car": True}
    f, c = RuleEngine().evaluate(rm)
    s = summarise(rm, f, c)
    assert s.rated is False and "Not rated" in s.rating_note and s.n_findings == 0
