"""Right to Walk section: scoring port, project suggestions, segmenting and validation."""
import json

from cfi_road_auditor.rtw import engine
from cfi_road_auditor.rtw.__main__ import run, write
from cfi_road_auditor.rtw.validate import check_file


def test_score_matches_app_demo():
    # DEMO answers from righttowalk src/app.js @1b379ca -> 43, red because the 100 m test is 'no'
    a = dict(gate="no", i1="yes", i2="partly", i3="no", i4="no", i5="yes", i6="no", i7="partly", i8="no", i9="no", i10="yes")
    r = engine.score_answers(a)
    assert r["score"] == 43 and r["band"] == "r"
    a["gate"] = "yes"
    assert engine.score_answers(a)["band"] == "a"


def test_cant_tell_left_out_and_no_footpath_forces_nf_items():
    r = engine.score_answers({"i1": "yes", "i8": "cant"})
    assert r["score"] == 100 and r["max_weight"] == 20
    r = engine.score_answers({"i1": "no", "i2": "yes", "i3": "yes"})
    assert r["score"] == round(15 / 81 * 100)        # every nf item counts as no, answered or not (as in the app)


def test_suggestions_follow_project_rule():
    assert engine.suggest_from_obs({"green": 3, "slab": 1, "parked": 1}) == {"i2": "no", "i7": "no"}
    assert engine.suggest_from_obs({"green": 1}) == {"i2": "partly", "i7": None}
    assert engine.suggest_from_obs({"parked": 2}) == {"i2": "no", "i7": None}
    assert engine.suggest_from_obs({"water": 1})["i7"] == "partly"
    assert engine.road_class(True, 3, True, False) == "arterial"


def _frame(d, clip, idx, **rtw):
    base = dict(on_footpath=True, stepped_onto_road=False, kinds=[], clear_width_m=2.0, two_abreast="yes", surface="yes",
                crossing_in_view=False, crossing=None, slow_traffic=None, side_access_in_view=False, ramp_tactile=None,
                kerb_height_ok="yes", dips_to_road_level=False, buffer=True, shade_or_seat=True, streetlight_visible=True,
                night=False, land_use="homes")
    base.update(rtw)
    p = d / clip / f"frame_{idx:06d}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"schema": "rtw-1", "clip": clip, "frame_index": idx, "reviewer": "test", "usable": True, "rtw": base}))
    return p


def test_side_is_cut_into_100m_checks(tmp_path):
    rev, fr = tmp_path / "rev", tmp_path / "pass1"
    (fr / "A" / "frames").mkdir(parents=True)
    for i in range(180):                                  # 180 s at 1.25 m/s = 225 m -> checks 0-100, 100-225 (25 m tail joins)
        (fr / "A" / "frames" / f"frame_{i:06d}.jpg").write_bytes(b"")
    for i in range(0, 180, 4):
        kw = {}
        if i == 8:
            kw = dict(kinds=[{"id": "parked", "new": True}], stepped_onto_road=True)
        if i == 12:
            kw = dict(kinds=[{"id": "parked", "new": False}])   # same car again: not counted twice
        if i == 100:
            kw = dict(crossing_in_view=True, crossing="partly")
        _frame(rev, "A", i, **kw)
    assert all(not check_file(p) for p in rev.rglob("*.json"))
    cfg = dict(road="Test road", slug="t", owner="gmda", reviews_dir=str(rev), frames_root=str(fr), sides={"Right": ["A"]},
               road_questions=dict(divider=True, lanes=3, through=True, gates=False))
    res = run(cfg)
    segs = res["sides"]["Right"]["segments"]
    assert [(s["from_m"], s["to_m"]) for s in segs] == [(0, 100), (100, 225)]
    assert segs[0]["obs"] == {"parked": 1} and segs[0]["answers"]["gate"] == "no" and segs[0]["band"] == "r"
    assert segs[0]["answers"]["i3"] == "no" and "i3" in segs[0]["auto"]
    assert segs[1]["answers"]["i3"] == "partly" and segs[1]["answers"]["i8"] == "cant"
    assert res["road_class"] == "arterial" and len(res["rows"]) == 2 and res["rows"][0]["status"] == "test"
    paths = write(res, tmp_path / "out")
    assert (tmp_path / "out" / "rtw_section.html").exists() and "xlsx" in paths


def test_validator_catches_bad_values(tmp_path):
    p = _frame(tmp_path, "B", 4, surface="bumpy", kinds=[{"id": "car", "new": True}], crossing="yes")
    errs = " ".join(check_file(p))
    assert "surface" in errs and "kinds[0].id" in errs and "crossing_in_view" in errs
