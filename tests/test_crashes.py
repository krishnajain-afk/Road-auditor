"""Crash records: flexible CSV parsing, placement on the track, MoRTH black-spot metrics and the CRS rules."""
from cfi_road_auditor.ingest.crashes import attach_crashes, load_crashes
from cfi_road_auditor.rules.engine import RuleEngine, evaluate_checklist
from cfi_road_auditor.schemas import Asset, AssetType, GeoPoint, RoadClass, RoadModel, Segment


def _track(n=41, step_m=25.0):
    # due north along a meridian: 1 deg lat ~ 111.2 km
    return [GeoPoint(lat=28.40 + i * step_m / 111_200.0, lon=77.05, t=float(i)) for i in range(n)]


def _rm(track):
    rm = RoadModel(road_class=RoadClass.URBAN_ARTERIAL, length_m=1000.0, track=track,
                   segments=[Segment(segment_id=f"S{i + 1:03d}", start_m=i * 100.0, end_m=(i + 1) * 100.0) for i in range(10)],
                   context={"capabilities": {"zebra_crossing": True, "traffic_signal": True, "speed_table": True, "pedestrian_signal": True, "refuge_island": True}})
    return rm


def test_csv_parsing_handles_police_style_columns(tmp_path):
    p = tmp_path / "c.csv"
    p.write_text("FIR No,Accident Date,Time,Latitude,Longitude,Accident Severity,Persons Killed,Victim Type\n"
                 "1,12/03/2024,22:40,28.4005,77.0500,Fatal,1,Pedestrian\n"
                 "2,2024-06-01,09:15,28.4010,77.0500,Grievous Injury,0,Two Wheeler rider\n"
                 "3,05-11-2025,,28.4100,77.0900,Minor,,Car\n"
                 "4,2025-01-20,1:00 am,,,Non Injury,0,\n")
    recs = load_crashes(str(p))
    assert [r.severity for r in recs] == ["fatal", "grievous", "minor", "non_injury"]
    assert recs[0].killed == 1 and recs[0].night is True and recs[0].road_user == "pedestrian" and recs[0].date == "2024-03-12"
    assert recs[1].road_user == "two_wheeler" and recs[1].night is False and recs[3].night is True
    p2 = tmp_path / "ch.csv"
    p2.write_text("chainage_m,severity,killed\n250,F,2\n0.3,GI,0\n")
    r2 = load_crashes(str(p2))
    assert r2[0].chainage_m == 250 and r2[0].killed == 2 and r2[1].severity == "grievous"


def test_placement_and_black_spot_metrics(tmp_path):
    tr = _track()
    rm = _rm(tr)
    rows = ["lat,lon,severity,killed,road_user,date"]
    for i in range(6):                              # six fatal / grievous crashes within ~120 m around Ch. 500
        lat = 28.40 + (440 + i * 24) / 111_200.0
        rows.append(f"{lat:.7f},77.05,{'fatal' if i % 2 else 'grievous'},{1 if i % 2 else 0},pedestrian,2024-0{i + 1}-01")
    rows.append("28.4000,77.0600,fatal,1,car,2024-07-01")   # 1 km east of the road: must stay unplaced
    p = tmp_path / "c.csv"; p.write_text("\n".join(rows) + "\n")
    recs = load_crashes(str(p))
    info = attach_crashes(rm, recs, period_years=3.0, source="c.csv")
    assert info["n_records"] == 7 and info["n_placed"] == 6 and info["n_unplaced"] == 1
    assert info["fatal"] == 3 and info["fatalities"] == 3 and info["pedestrian"] == 6
    s5 = next(s for s in rm.segments if s.segment_id == "S005")
    assert s5.metrics["crashes_total"] >= 2 and s5.metrics["crashes_fg_500m_3yr"] == 6
    assert "S005" in info["black_spot_segments"] and "S001" not in info["black_spot_segments"]
    # a 1.5-year dataset is scaled up to the 3-year MoRTH window
    rm2 = _rm(_track())
    attach_crashes(rm2, load_crashes(str(p)), period_years=1.5)
    assert next(s for s in rm2.segments if s.segment_id == "S005").metrics["crashes_fg_500m_3yr"] == 12


def test_crs_rules_fire_and_checklist_item_2_is_assessed(tmp_path):
    tr = _track()
    rm = _rm(tr)
    rows = ["chainage_m,severity,killed,road_user"] + [f"{480 + i * 5},fatal,1,pedestrian" for i in range(5)]
    p = tmp_path / "c.csv"; p.write_text("\n".join(rows) + "\n")
    attach_crashes(rm, load_crashes(str(p)))
    findings, comp = RuleEngine().evaluate(rm)
    by = {}
    for f in findings:
        by.setdefault(f.rule_id, []).append(f)
    assert "CRS-001" in by and by["CRS-001"][0].severity.value == "critical" and by["CRS-001"][0].finding_id.split("-")[-2] == "CRS"
    assert "CRS-002" not in by                     # 5 fatalities < 10
    assert "CRS-003" in by and "CRS-004" in by     # pedestrians struck, no crossing in the model
    assert len(by["CRS-001"]) == 1                 # the 500 m windows of neighbouring segments merge into one black spot
    item2 = next(c for c in evaluate_checklist(comp) if c.n == 2)
    assert item2.status == "deficient"
    # with a zebra in the segment, CRS-004 is satisfied
    rm.assets.append(Asset(asset_id="A1", asset=AssetType.ZEBRA_CROSSING, chainage_m=490.0, confidence=0.9))
    f2, _ = RuleEngine().evaluate(rm)
    assert not any(f.rule_id == "CRS-004" for f in f2)
    # without crash data the rules are honestly 'not assessed'
    _, comp0 = RuleEngine().evaluate(_rm(_track()))
    assert {c.status for c in comp0 if c.rule_id.startswith("CRS")} == {"not_assessed"}
    assert next(c for c in evaluate_checklist(comp0) if c.n == 2).status == "manual"
