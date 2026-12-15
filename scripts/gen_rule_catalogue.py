"""Generate docs/RULES.md (human-readable catalogue of every rule, grouped by category) from the YAML rule base."""
import os, sys, yaml
from collections import defaultdict
ROOT = os.path.join(os.path.dirname(__file__), "..")
rules = yaml.safe_load(open(os.path.join(ROOT, "cfi_road_auditor/rules/data/irc_rules.yaml"), encoding="utf-8"))["rules"]
cl = yaml.safe_load(open(os.path.join(ROOT, "cfi_road_auditor/rules/data/irc_sp88_checklist.yaml"), encoding="utf-8"))
item_of = defaultdict(list)
for s in cl["sections"]:
    for it in s["items"]:
        for rid in it["rules"]:
            item_of[rid].append(f"{s['id']}.{it['n']}")
by_cat = defaultdict(list)
for r in rules:
    by_cat[r["category"]].append(r)
NAMES = {"pavement": "Pavement condition", "cross_section": "Cross-section & geometry", "markings": "Road markings", "pedestrian": "Pedestrians & accessibility (Right to Walk)",
         "signs": "Traffic signs", "traffic_calming": "Traffic calming & school zones", "intersection": "Intersections & signals", "lighting": "Lighting",
         "roadside": "Roadside hazards & barriers", "parking": "Parking", "encroachment": "Encroachment & vending", "public_transport": "Bus stops",
         "work_zone": "Work zones", "speed": "Speed", "cyclists": "Cyclists / NMT", "drainage": "Drainage"}
out = ["# CFI Road Auditor - rule catalogue", "", f"{len(rules)} rules. Generated from `cfi_road_auditor/rules/data/irc_rules.yaml` by `scripts/gen_rule_catalogue.py`; edit the YAML, not this file.", "",
       "Each rule: what the standard requires, how the tool checks it (which measured quantity or detected asset), the severity x likelihood used for the IRC:SP:88 risk matrix, who fixes it, and the IRC:SP:88 Stage-5 checklist items it informs. **Needs** says what the media must provide: *classical* = works on any video, *detector* = needs the learned damage/sign model, *vision* = needs the Claude vision checklist pass or a reviewed checklist file, *GPS* = needs a track, *drive only* = camera on the carriageway, *crash records* = needs the crash CSV (`--crashes`).", ""]
VISION_ONLY = {"footpath_obstruction", "kerb_ramp", "footpath_end", "drain_grating", "tree_pit_open", "property_access", "side_road_junction", "cycle_track", "refuge_island",
               "pedestrian_signal", "guardrail", "crash_barrier", "bus_stop", "bus_bay", "school_zone", "work_zone", "construction", "drain", "median_opening", "hawker_encroachment",
               "wrong_side_vehicle", "open_manhole", "waterlogging", "debris", "footpath_slippery", "sign_pedestrian_diversion", "speed_table", "bollard", "street_light", "median"}
VISION_METRICS = {"footpath_width_m", "footpath_present", "footpath_obstructed", "kerb_height_m", "footpath_continuous", "footpath_both_sides", "tactile_guiding_present", "tactile_guiding_broken",
                  "footpath_headroom_ok", "commercial_frontage", "footpath_luma", "pedestrians_on_carriageway", "median_width_m"}
def needs(r):
    chk = r["check"]; n = []
    if r.get("requires_mode") == "drive": n.append("drive only")
    a = chk.get("asset"); m = chk.get("metric")
    if a in VISION_ONLY or any(x in VISION_ONLY for x in chk.get("requires", []) + chk.get("requires_all", [])): n.append("vision")
    if m in VISION_METRICS or (chk.get("metric_lt") and next(iter(chk["metric_lt"])) in VISION_METRICS): n.append("vision")
    if m in ("curve_radius_m", "gradient_pct", "speed_kmph_p85"): n.append("GPS")
    if m and (m.startswith("crashes_") or m.startswith("fatalities")): n.append("crash records")
    if a in ("crack_longitudinal", "crack_transverse", "crack_alligator", "manhole", "patch"): n.append("detector")
    if chk.get("attr") in ("text", "condition", "working", "mounting_height_m") and a and a.startswith("sign"): n.append("vision")
    return ", ".join(dict.fromkeys(n)) or "classical"
for cat in sorted(by_cat, key=lambda c: list(NAMES).index(c) if c in NAMES else 99):
    out += [f"## {NAMES.get(cat, cat)} ({len(by_cat[cat])})", "", "| Rule | Deficiency | Standard | Severity / likelihood | Needs | Agency | IRC:SP:88 items |", "|---|---|---|---|---|---|---|"]
    for r in by_cat[cat]:
        out.append(f"| **{r['id']}** | {r['title']}<br><span style='color:#5b6470'>{r['requirement']}</span> | {r['standard_ref']} | {r.get('severity', 'medium')} / {r.get('likelihood', 'occasional')} | {needs(r)} | {r.get('agency', '')} | {', '.join(item_of.get(r['id'], [])) or '-'} |")
    out.append("")
open(os.path.join(ROOT, "docs/RULES.md"), "w", encoding="utf-8").write("\n".join(out))
print(len(rules), "rules written to docs/RULES.md")
