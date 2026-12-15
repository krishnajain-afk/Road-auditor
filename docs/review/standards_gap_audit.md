# Standards gap audit — CFI Road Auditor rule base vs. IRC knowledge base (Right-to-Walk extension)

**Scope.** Read-only cross-check of `cfi_road_auditor/rules/data/irc_rules.yaml` (66 rules, v0.1.0) and `irc_sp88_checklist.yaml` (66 IRC:SP:88 Stage-5 items) against `docs/research/irc_standards_kb.md` (KB entry ids quoted as `PD-01`, `KB-08` etc.), `docs/research/auditor_workflow_and_personas.md`, the engine (`rules/engine.py`), the data model (`schemas.py`) and the vision pass (`vlm/claude_vision.py`). Nothing under `cfi_road_auditor/` was modified.

**Reviewed:** 2026-12-15. **Caveat inherited from the KB:** the KB itself was compiled from search excerpts and secondary reproductions (KB preamble), so every clause number below is "consistent with the KB", not "verified against the IRC PDF". Items marked **[verify]** should be checked against the primary code before being hard-coded.

**Legend.** OK = reference, threshold, severity and logic consistent with the KB · FIX = concrete correction given (exact YAML line) · UNSURE = KB and rule disagree or the KB itself is low/medium confidence; flag in report rather than fail · *needs:* = attribute/asset the engine or the vision schema cannot supply today.

**Headline numbers.** 66 rules: **40 OK**, **20 FIX**, **6 UNSURE**. All 66 checklist items reference valid rule ids and every rule is mapped to at least one item. 11 engine-level defects found (section 1.8, E1–E11). 41 missing Right-to-Walk checks drafted (section 2), of which **8 can run today** with no code change, 3 need a one-line mapping in `vlm_to_metrics` / `vlm_to_detections`, and the rest need new vision fields / asset types (section 3).

---

## 1. Rule-by-rule check

Column key: **Ref** = standard_ref (code, year, clause plausibility) · **Thr** = numeric threshold vs KB · **S/L** = severity / likelihood vs IRC:SP:88 4×4 matrix (Catastrophic = critical, Serious = high, Minor = medium, Limited = low) · **Logic** = check type, applies_to, op direction, tolerance.

### 1.1 Pavement (PAV)

| Rule | Verdict | Ref | Thr (KB) | S/L | Logic / fix |
|---|---|---|---|---|---|
| PAV-001 Pothole | **OK** | IRC:82-2015 ✓ (2023 revision exists, KB §0) | bands 0.3 / 0.45 m ≈ PV-03/PV-04 (200–450 mm medium, > 450 mm high) | high/probable ✓; `severity_by_size` escalates to critical > 0.45 m — fine for 2W | `asset_conf` ✓; engine excludes `where=footpath` (routed to PED-011) ✓ |
| PAV-002 Pothole density | **UNSURE** | IRC:82 Table 1 ✓ | KB expresses potholes as **% area** (PV-05..07: Fair 0.5–1 %, Poor > 1 %), never "per km". Rule text "Fair < 2/km; Poor ≥ 5/km" is not in the KB. | ok | Keep per-km as a documented proxy; change `requirement:` to "IRC:82 Table 1 rates potholes by % area (Poor > 1 %); ≥ 5 potholes/km used as the video proxy" and `confidence: medium`. |
| PAV-003 Alligator cracking | **OK** | IRC:82 cl.4.2 **[verify]**; PV-23 ✓ 10 % | ✓ | medium/occasional ✓ | `asset_conf` cannot test the 10 % area criterion; every instance is flagged — acceptable as a maintenance observation (confidence already medium) |
| PAV-004 Long./trans. cracking | **FIX** | ✓ PV-23 (3 mm) | ✓ | low/occasional ✓ | Only `crack_longitudinal` checked; `crack_transverse` is a `DAMAGE_ASSETS` detector output with no rule. Add a twin rule or: `check: {type: asset_conf, asset: crack_transverse, min_conf: 0.45}` as PAV-004b. |
| PAV-005 Open / sunken manhole | **FIX** | "IRC:86 Cl. on utilities" is vague; KB PV-26 attributes the ±6 mm flush rule to IRC:SP:50-2013 / IS 1726 | ±6 mm ✓ PV-26 | critical/probable ✓ (DR-19 "critical hazard") | `standard_ref: "IRC:SP:50-2013 (utility covers flush ± 6 mm, PV-26); IS 1726 / EN 124 (cover class); IRC:SP:88-2019 Checklist item 55"` |
| PAV-006 Water-logging | **OK** | IRC:SP:42-2014, IRC:SP:50-2013 ✓ DR-18 (high) | — | medium/occasional ✓ | Recommendation says "camber 2–2.5 %"; KB DR-01 gives 1.7–2.0 % for BC/SDBC (2–2.5 % only for thin surfacing DR-02). Cosmetic. |
| PAV-007 Debris | **FIX** | IRC:SP:55-2014 ✓; "IRC:103-2012 Cl. 5.3" — KB places footpath clauses in **cl.6.1.x** (PD-01 cl.6.1.3, PD-07 cl.6.1.5) **[verify]** | — | medium/occasional; `users: [motorcyclists]` only, although the title covers the footpath | `users: [motorcyclists, pedestrians, cyclists]`; see PED-034 (section 2) for the footpath-specific severity. |

### 1.2 Cross-section (XS)

| Rule | Verdict | Ref | Thr (KB) | S/L | Logic / fix |
|---|---|---|---|---|---|
| XS-001 Lane width | **FIX** | IRC:86-2018 ✓; "IRC:73-1980 Cl. 5" → KB CW-01/05/07 cite **cl.6 / 6.1** | 3.5 m UA ✓ CW-01; 3.0 m UL ✓ CW-02; 3.75 EXP ✓ CW-04. **MDR 3.25 contradicts CW-01 (3.5 m, high)**. USA/UC 3.25 sits inside CW-03 (3.0–3.5) — defensible. ODR/VR "lane" is undefined (CW-05/06: single 3.75 / intermediate 5.5) | medium/probable ✓ | `threshold: {urban_arterial: 3.5, urban_sub_arterial: 3.25, urban_collector: 3.25, urban_local: 3.0, national_highway: 3.5, state_highway: 3.5, major_district_road: 3.5, other_district_road: 3.0, village_road: 3.0, expressway: 3.75}` and `standard_ref: "IRC:86-2018 Cl. 6 Table (urban) / IRC:73-1980 Cl. 6.1 (rural) / IRC:SP:99-2013 (expressway) ..."` |
| XS-002 Carriageway < 2-lane | **FIX** | IRC:73 "Cl. 5.2" → cl.6.1 (CW-07) | 7.0 m ✓ CW-07 (7.5 m with raised kerbs, CW-08). **Expressway 14.0 m is wrong**: CW-04 = 2 lanes × 3.75 per carriageway = 7.5 m. Rule has no `applies_to`, so single-lane VR (3.75 m standard, CW-05) and intermediate ODR (5.5 m, CW-06) are always "sub-standard". | medium/occasional ✓ | `check: {type: segment_metric, metric: carriageway_width_m, op: "<", threshold: {urban: 7.0, rural: 7.0, expressway: 7.5}, min_conf: 0.5, tolerance: 0.25}` and add `applies_to: [expressway, national_highway, state_highway, major_district_road, urban_arterial, urban_sub_arterial, urban_collector]` |
| XS-003 Curve radius | **OK** | IRC:38-1988 ✓; formula e=0.07 f=0.15 ✓ GH-01/14; table numbers **[verify]** | 50→90, 60→130, 80→230 ✓ GH-13/GH-04. Engine `_MIN_RADIUS[120]=520` is below GH-12 (670 m absolute for expressways) — note for `geometry/road.py`. | high/probable ✓ | ✓ |
| XS-004 Gradient | **FIX** | IRC:73-1980 ✓; IRC:SP:23 ✓ | Requirement text "ruling 3.3 % plain; 5 % rolling; 6 % mountainous; 7 % steep" **mis-states IRC:73**: GV-01 ruling/limiting/exceptional = 3.3/5/6.7 for **plain and rolling**, GV-02 mountainous 5/6/7, GV-03 steep 6/7/8. Thresholds {plain 5, rolling 6, mountainous 7, steep 8} mix limiting (plain) with exceptional (others). | medium/occasional ✓ | Flag at the *limiting* gradient: `threshold: {plain: 5.0, rolling: 5.0, mountainous: 6.0, steep: 7.0}`; `requirement: "Gradient <= ruling (3.3 % plain/rolling, 5 % mountainous, 6 % steep); limiting 5 / 6 / 7 %; exceptional 6.7 / 7 / 8 % (IRC:73 Table, GV-01..03)."` |
| XS-005 Narrow lane + 2W | **OK** | IRC:SP:88 checklist ✓ | 3.0 m ✓ CW-02 | medium/probable ✓ | ✓ (medium confidence appropriate) |
| XS-006 Median width | **OK** | IRC:86-2018 ✓ MD-01 (1.2 m, high); IRC:SP:84 4.5 m ✓ MD-03 | 1.2 m applied to **all** classes; for 4L/6L NH the standard raised median is 4.5 m (MD-03) and 1.5–2.5 m built-up (MD-05, low). | medium/occasional ✓ | Optional: `threshold: {urban: 1.2, rural: 1.5, expressway: 4.5}` (MD-05 low → keep `confidence: medium` for rural). |

### 1.3 Markings (MRK)

| Rule | Verdict | Ref | Thr (KB) | S/L | Logic / fix |
|---|---|---|---|---|---|
| MRK-001 Zebra stripe width | **OK** (lenient) | IRC:35-2015 cl.6.5.1 **[verify]**; PD-17/MK-15 500/500 ✓ | KB hard-fail set (§18): stripe ≠ 400–600 mm. Rule band [0.38, 0.65] is wider than ±100 mm; acceptable as IPM tolerance but document it. | low/occasional ✓ | Optional tighten: `threshold: [0.40, 0.60]` with `tolerance` note in `requirement`. |
| MRK-002 Zebra length | **FIX** | IRC:35 ✓; IRC:103 "Cl. 7.2" **[verify]** | PD-18: 2.0 m min, 2.5–4.0 typical (medium). Requirement text says "4.0 m on arterials" but threshold is 2.0 for every class → text/threshold mismatch. | low/occasional ✓ | `threshold: {urban_arterial: 4.0, urban_sub_arterial: 3.0, urban: 2.0, rural: 2.0, expressway: 2.0}` with `tolerance: 0.5` and `confidence: medium` (PD-18 is medium). `_threshold()` resolves class before group, so the mix works. |
| MRK-003 Zebra w/o advance sign | **OK** | IRC:67-2022 ✓; SG-28 (50 m urban, *roads ≥ 50 km/h*, medium); IRC:103 "Cl. 7.2.4" **[verify]** | 40–50 m ✓; 120 m window ✓ | high/probable — SG-28 is medium confidence → `confidence: medium` | Consider `requires_speed_ge: 40` (SG-28 qualifier) so 30 km/h local streets are not failed. |
| MRK-004 Zebra w/o stop line | **OK** | IRC:35 "Cl. 6.4" **[verify]**; MK-11 200/300 mm ✓; setback: PD-19 says 2–3 m, MK-12 says 1.0–1.5 m (KB internally inconsistent, both medium) | ✓ | medium/probable ✓ | ✓ 15 m window is generous enough for either setback |
| MRK-005 Lane line width | **OK** | IRC:35 "Cl. 4.2 / Table 1" vs KB MK-01 **cl.4.6.9** **[verify]** | 100 mm urban ✓ MK-01; 150 highways ✓ MK-02; edge 150–200 ✓ MK-09 | info/improbable ✓ | ✓ bands include edge lines, sensible |
| MRK-006 No centre line | **OK** | ✓ MK-07 | 5.5 m trigger ✓ (CW-06 intermediate lane) | medium/probable ✓ | ✓ |
| MRK-007 Stop line thickness | **OK** | ✓ MK-11 | [0.17, 0.40] ✓ | info/improbable ✓ | ✓ |

### 1.4 Pedestrian (PED)

| Rule | Verdict | Ref | Thr (KB) | S/L | Logic / fix |
|---|---|---|---|---|---|
| PED-001 No footpath | **FIX** | "IRC:103-2012 Cl. 5.1 / Table 1" → KB PD-01 **cl.6.1.3** (high) **[verify]**. Note personas doc §6.7 cites "IRC:103-**2022**"; KB §0 says 2012 is current — resolve against the IRC 2026 catalogue. | 1.8 m ✓ PD-01; 2.5 commercial ✓ PD-03; 4.0 ✓ PD-04 | critical/frequent = Intolerable. Per Austroads/SP:88 a pedestrian struck at speed is *Serious*, not *Catastrophic*; `high/frequent` gives the same cell. | `standard_ref: "IRC:103-2012 Cl. 6.1.3 (clear width 1.8 m, PD-01) & Cl. 6.1.5.2 (2.5 m commercial, PD-03); IRC:SP:88-2019 Checklist item 40"`; `severity: high`. Logic ✓ (`footpath_assessed` gate prevents false fails). |
| PED-002 Width < 1.8 m | **FIX** (ref) | as above → `Cl. 6.1.3` | ✓ PD-01 | high/probable ✓ | Land-use minima (2.5 / 3.0 / 4.0 m) not applied — see PED-024 (section 2). *needs:* `commercial_frontage` metric. |
| PED-003 Obstructed | **UNSURE** | "Cl. 5.3" → PD-07/PD-30 cite **cl.6.1.5** **[verify]** | — | high/probable ✓ | `footpath_obstructed > 0.5` = majority of frames obstructed; fine. |
| PED-004 Pedestrians on carriageway | **FIX** (logic) | ✓ | 1.5/frame — no KB basis; proxy | high/frequent ✓ | In drive mode `pedestrian_per_frame` comes from YOLO and counts **all** pedestrians (footpath included); `requires_flag_false: has_footpath` is also true when the footpath was simply *not assessed* (flag defaults False). Prefer the VLM count: `check: {type: segment_metric, metric: pedestrians_on_carriageway, op: ">", threshold: 1.0}` (pipeline `_promote_vlm_metrics` already exposes it) and keep the old check as fallback only when `footpath_assessed` is true (engine needs `requires_flag_true`, §1.8). |
| PED-005 Crossing spacing | **OK** | IRC:103 "Cl. 7.1" **[verify]**; PD-21 ≤ 250 m (medium) | 300 m max gap = 250 m + tolerance ✓; 80–150 m in CBD (PD-21) not modelled | high/probable; `confidence: medium` (PD-21 is medium) | `spacing` counts only `zebra_crossing`; signalised, refuge-only, raised or grade-separated crossings do not reset the gap → false positives. Engine needs `alt_assets` on `spacing` (§1.8): `alt_assets: [pedestrian_signal, speed_table, refuge_island]`. |
| PED-006 No refuge on wide road | **FIX** (logic) | IRC:103 "Cl. 7.3" **[verify]**; PD-15/MD-12 1.2 abs / 1.5–2.0 ✓ | 11 m vs PD-15 "> ~10 m / ≥ 4 lanes" (medium) ✓ | high/probable ✓ | `requires_metric` is evaluated as **max over the whole audit**, not at the crossing (engine `_chk_asset_requires`), so a zebra on a 7 m stretch is failed if the road is 11 m anywhere. Engine fix in §1.8; no YAML change. |
| PED-007 Signal w/o ped phase | **OK** | IRC:93-1985 "Cl. 5" **[verify]**; TS-12 ✓ (IRC:103) | — | high/probable ✓ | ✓ ±40 m |
| PED-008 Signal w/o zebra | **OK** | ✓ IN-13 (high) | — | high/probable ✓ | ✓ |
| PED-009 Kerb height | **FIX** | IRC:86 ✓ (KB-02/03); but the governing footpath value is **IRC:103-2012 cl.6.1.4 ≤ 150 mm** (KB-04/PD-08, high; hard-fail set "> 150 mm") | Band [0.10, 0.22] accepts 220 mm — contradicts the hard-fail set. | low/occasional. For Right-to-Walk a 200 mm kerb makes the footpath unusable for wheelchairs/elderly → `medium` | `check: {type: segment_metric, metric: kerb_height_m, op: outside, threshold: [0.10, 0.17]}` (150 mm + 20 mm IPM tolerance); `standard_ref: "IRC:103-2012 Cl. 6.1.4 (footpath <= 150 mm above carriageway, PD-08/KB-04); IRC:86-2018 kerb types (KB-01..03)"`; `severity: medium` |
| PED-010 Guardrail absent | **UNSURE** | "IRC:103-2012 Cl. 8" **[verify]**; KB PD-25 (medium) and PD-34 (**low**: fencing only where a crossing exists within 100 m). IRC:103 treats railings as a last resort, so "absent guardrail = deficiency" is contestable. | thresholds are exposure proxies | medium/probable → suggest `severity: low`, `confidence: low` | Logic ✓ (`requires_count_zero: guardrail`). Recommendation "max height 1.1 m" ✓ PD-25. |
| PED-011 Footpath surface broken | **FIX** (ref) | "IRC:103 Cl. 5.4 / 5.2" **[verify]**; the quantitative basis is **Harmonised Guidelines 2021 (PD-33: ≤ 6 mm, 12 mm bevelled)** | ✓ | medium/probable ✓ | `standard_ref: "IRC:103-2012 Cl. 6.1 (footpath surface firm, even, non-slip); Harmonised Guidelines for Universal Accessibility 2021 (level difference <= 6 mm, 12 mm bevelled, PD-33); IRC:SP:88-2019 Checklist item 40"`. Cross-fall 1.5–2 % ✓ PD-09. |
| PED-012 Obstruction in clear width | **OK** | "Cl. 5.1 & 5.3" → cl.6.1.3 / 6.1.5 **[verify]**; PD-30 (high) ✓ | ✓ | high/frequent = Intolerable for *every* pole — consider `likelihood: probable` unless `pedestrian_per_frame` is high | `asset_conf footpath_obstruction` ✓ |
| PED-013 Two-wheelers on footpath | **OK** | IRC:103 cl.5.3 **[verify]**; PD-12 bollard gap ≥ 0.9 m (high); "0.9–1.2 m" upper bound not in KB; MV Act s.184 ✓ | — | high/frequent ✓ | `asset_attr wrong_side_vehicle where==footpath` works with today's VLM hazards; semantically odd label, fine. |

### 1.5 Signs (SGN)

| Rule | Verdict | Ref | Thr (KB) | S/L | Logic / fix |
|---|---|---|---|---|---|
| SGN-001 Hump w/o sign | **OK** | IRC:99-2018 "Cl. 6.4" **[verify]**; SG-26/TC-12 40 m ✓ | ✓ | high/probable ✓ | ✓ |
| SGN-002 Hump unmarked | **OK** | IRC:35 "Cl. 7" **[verify]**; TC-11/MK-26 ✓ | — | critical/probable (Intolerable). Defensible for 2W at night (TC-19 "non-compliant hazard"); `high` would be the strict SP:88 reading. | `asset_attr marked == false` ✓ (VLM `hump_marked`) |
| SGN-003 Mounting height | **FIX** | IRC:67-2022 ✓; SG-14 urban 2.0–2.5 (≥ 2.1 m over footpath in 2022) ✓. **Rural: SG-15 = 2.0–2.5 m above crown (1.5 m older practice)**; rule's rural band [1.4, 2.3] fails a code-compliant 2.5 m sign. | — | low/occasional ✓ | `threshold: {urban: [1.9, 2.6], rural: [1.4, 2.6], expressway: [1.8, 2.6]}` |
| SGN-004 Signal ahead sign | **OK** | ✓ | 50 km/h gate ✓ | medium/occasional ✓ | ✓ |
| SGN-005 No speed-limit sign | **OK** | ✓ SL-01, SG-22 (low) | 1 km ✓ | medium/probable ✓ | `alt_assets` requires OCR `text` ✓ |
| SGN-006 Curve w/o chevrons | **OK** | ✓ SG-40 / GH-22 | ✓ | high/probable ✓ | ✓ |
| SGN-007 Sign damaged / faded | **OK** | ✓ SG-37 | — | medium/occasional ✓ | ✓ |
| SGN-008 Sign size | **OK** | IRC:67-2012 Table 15.1 ✓ SG-05..09 | 600/750/900/1200/1500 ✓; engine `_threshold("sign_size_for_speed")` tops out at 1.2 m — **1.5 m expressway case missing** (engine, §1.8) | low/occasional ✓ | ✓ |
| SGN-009 Sign lateral clearance | **OK** | ✓ SG-16/17 (0.3 m 2022, 0.6 m 2012) | ✓ | low/occasional ✓ | ✓ |

### 1.6 Traffic calming, intersections, lighting (TC / INT / LGT)

| Rule | Verdict | Ref | Thr (KB) | S/L | Logic / fix |
|---|---|---|---|---|---|
| TC-001 Hump on arterial/NH | **OK** | IRC:99-2018 "Cl. 6.1" **[verify]**; TC-08 (medium) ✓; MoRTH circular plausible | — | high/probable ✓ | `applies_to` ✓; speed tables are a separate asset ✓ |
| TC-002 Hump profile | **OK** | ✓ TC-01/02/03 | chord [2.7, 10.0] = 3.0–9.5 ± tolerance ✓; height 100 mm not checked (*needs:* `height_m`) | medium/probable ✓ | ✓ |
| TC-003 School zone | **FIX** (logic + ref) | IRC:99 "Cl. 7" **[verify]**; **IRC:SP:32-2023** (SZ-01..04) and MV (Driving) Regs 2017 reg.16(5) (25 km/h, SZ-01 high) missing | ✓ | critical/probable ✓ | `asset_requires` is **OR** over `requires`, so one zebra alone satisfies "sign + calming + crossing". Split into TC-003 (sign) + TC-004 (crossing/calming) — YAML in section 2 (TC-004/TC-005) — or add `requires_all` to the engine. `standard_ref: "IRC:SP:32-2023 (school zones, SZ-04); IRC:99-2018 Cl. 7; IRC:67-2022 'School Ahead'; MV (Driving) Regulations 2017 reg. 16(5) (25 km/h)"` |
| INT-001 Signal w/o stop line | **OK** | ✓ MK-11/12 | — | medium/probable ✓ | ✓ |
| INT-002 Signal dark | **OK** | ✓ | — | critical/probable ✓ | ✓ |
| INT-003 No channelisation | **OK** | IRC:SP:41 "Cl. 6" **[verify]** | — | medium/probable ✓ | ✓ |
| INT-004 Heading change w/o sign | **OK** | ✓ | — | medium/occasional ✓ | ✓ |
| INT-005 Signal head height | **OK** | IRC:93 "Cl. 4.3" **[verify]**; TS-01 2.5 m (high) ✓ | 2.3 = 2.5 − tolerance ✓ | low/occasional ✓ | ✓ |
| LGT-001 Inadequate lighting | **FIX** (text) | IS 1944 ✓, but the ref text maps classes wrongly: KB LT-01..04 = A1 arterial **30 lux**, A2 **15**, B1 collectors **8**, B2 local **4** (rule says "collector 15, local 8") | `road_luma < 45` (0–255) is a camera proxy, not lux — keep, but tag `needs_field_verification (lux meter)` | high/probable ✓ | `standard_ref: "IS 1944 Pt.1 & 2: A1 arterial 30 lux, A2 15 lux, B1 collector 8 lux, B2 local 4 lux (LT-01..04); uniformity Emin/Eavg >= 0.4 (A), 0.3 (B); IRC:SP:88 Checklist 5.7"` |
| LGT-002 Uniformity | **OK** | ✓ LT-01..04 (0.4 A / 0.3 B) | 0.3 lenient ✓ | medium/probable ✓ | ✓ |
| LGT-003 Crossing unlit | **UNSURE** | IRC:103 "Cl. 9" **[verify]**; LT-08 says **1.5 × adjoining road** (relative), rule uses absolute `road_luma ≥ 60` | proxy | high/probable ✓ | Better: compare crossing-segment luma with the median of the audit (engine: `relative_to: audit_median, factor: 1.5`). |
| LGT-004 Junction unlit | **OK** | ✓ LT-01..04, IN-16 | — | high/probable ✓ | `count_zero: [street_light, pole]` — any pole suppresses the finding (lenient, acceptable) |

### 1.7 Roadside, parking, bus, work zone, speed, NMT, drainage

| Rule | Verdict | Ref | Thr (KB) | S/L | Logic / fix |
|---|---|---|---|---|---|
| RSH-001 Rigid object in clear zone | **UNSURE** | IRC:119-2015 ✓ RS-01..04 | Rural 3.0 m = RS-01 (≤ 60 km/h); NH at 100 km/h needs 7–9 m (RS-03), EXP 9–11 (RS-04). Urban 0.6 m = LT-13 pole setback (medium). Thresholds are a floor, not the standard. | high/occasional ✓ | Speed-keyed threshold needs an engine token (e.g. `threshold: clear_zone_for_speed`). Until then keep, `confidence: medium` ✓. |
| RSH-002 Barrier damaged | **OK** | IRC:119 "Cl. 5 & 7" **[verify]**; RS-08 710 mm (medium) ✓; RS-19 | — | high/occasional ✓ | ✓ |
| RSH-003 Median opening | **OK** | IRC:SP:84 "Cl. 7" **[verify]**; MD-09 ≥ 2 km / 500 m built-up ✓ | — | high/probable | `asset_conf` flags *designed* openings too; add `extra_tags: needs_field_verification` behaviour for this rule (engine) or `severity: medium`. |
| RSH-004 Animals | **OK** | ✓ | 0.3/frame proxy | high/probable ✓ | ✓ |
| PRK-001 On-street parking | **UNSURE** | IRC:SP:12-2015 ✓ BP-16 (15 m) | Check is a *density* (> 1 parked/frame); requirement text is about the 15 m junction rule → text/check mismatch. | medium/probable ✓ | Either reword `requirement` to "parking density" or implement `asset_forbidden_near` (documented in the YAML header, **not implemented** in the engine, §1.8). |
| PRK-002 Hawker encroachment | **OK** | ✓ BP-20/21; Street Vendors Act 2014 ✓ | — | medium/probable ✓ | ✓ |
| BUS-001 Bus stop w/o bay | **FIX** (ref) | "IRC:80-1981 (3 m wide, **75 m long**)": KB BP-01/02 = **18 m per bus**, overall lay-by 103 m incl. tapers; 75 m is the junction setback (BP-04). **IRC:80-2020** exists (KB §0). | — | medium/occasional ✓ | `standard_ref: "IRC:80-2020 (bus bay 18 m per bus, 3.0-3.5 m wide, entry taper 1:12; stop >= 75 m downstream of junction, BP-01..04); IRC:SP:88 Checklist item 48"` |
| WZ-001 Work zone unsigned | **FIX** (text) | IRC:SP:55-2014 ✓; **taper formula mis-quoted**: WZ-05 = `W·S²/155` (S ≤ 60) and **`0.6·W·S`** (S > 60), rule says `W*S` | 200 m window ✓ (WZ-02/03) | critical/probable ✓ WZ-25 | `standard_ref: "IRC:SP:55-2014 Cl. 4-5: advance warning 50-300 m urban / 500 m-1.5 km NH (WZ-02..04); taper L = W*S^2/155 (S<=60) or 0.6*W*S (S>60) (WZ-05); cones per Table 5.9; night lamps (WZ-19)"` |
| WZ-002 Open excavation | **FIX** (logic) | IRC:SP:55 ✓ WZ-24 (high); MV Act s.198A ✓ | — | critical/**frequent** on every `construction` hazard over-claims: the check does not test "without barricading". | Until the vision pass reports `barricaded`, use `likelihood: probable`; replacement rule WZ-004 in section 2. |
| SPD-001 Speed | **OK** | ✓ SL-01 (70 municipal, 100 4-lane, 120 EXP) | +10 km/h margin ✓ (SL-07 5 % enforcement tolerance) | medium/probable ✓ | Engine `STATUTORY_SPEED` for urban classes (30/50/60) is design-speed-based, not S.O.1522(E) (70) — conservative, document it. |
| NMT-001 Cyclists w/o track | **FIX** (bug) | IRC:11-2015 ✓ CW-16 | — | medium/probable ✓ | `requires_count_zero: cycle_track` — **`cycle_track` is not an `AssetType`**, so the count is always 0 and the rule fires whenever cyclists > 0.5/frame. Add `CYCLE_TRACK = "cycle_track"` to `AssetType` and a vision field (section 3), or set `confidence: low` and tag `needs_field_verification`. |
| DRN-001 Open drain | **OK** | IRC:SP:50-2013 ✓ DR-13; "IRC:103 Cl. 5" **[verify]**; DR-19 (high) | — | critical/probable ✓ | Only VLM `drain_uncovered` maps to `drain`, so every `drain` asset is open ✓ today; if a detector ever emits covered drains this must become `asset_attr drain covered == false`. |

### 1.8 Cross-cutting / engine defects found during the check

| # | Issue | Where | Effect | Suggested fix |
|---|---|---|---|---|
| E1 | `asset_requires.requires_metric` uses **max over all segments** | `engine.py` `_chk_asset_requires` | PED-006 false positives | evaluate `rm.segments` at `self._segment_at(rm, a.chainage_m)` per asset |
| E2 | `asset_requires` is OR-only | engine | TC-003 passes with any one device | add `requires_all: [...]` (every listed asset must be present in the window) |
| E3 | `spacing` has no alternative assets | `_chk_spacing` | PED-005 ignores signalised / raised / refuge crossings | `alt_assets` param, pool like `_chk_asset_presence` |
| E4 | No `requires_flag_true` | `_chk_segment_metric` | PED-004 cannot be gated on `footpath_assessed` | add symmetric param |
| E5 | `asset_size` and `asset_forbidden_near` are documented in the YAML header but **not implemented** (`_chk_asset_size`, `_chk_asset_forbidden_near` absent) | header vs engine | any rule using them → `not_assessed: unknown check type` | implement or delete from header; `asset_forbidden_near` is exactly what PRK-001/BP-16/BP-17 need |
| E6 | `sign_size_for_speed` returns 1.2 m for all V > 80 | `_threshold` | SGN-008 never asks 1.5 m on expressways (SG-09) | `... else 1.5 if rm.road_class == RoadClass.EXPRESSWAY else 1.2` |
| E7 | `_MIN_RADIUS[120] = 520` | `geometry/road.py` | XS-003 lenient on expressways (GH-12: 670 abs / 1000 desirable) | `120: 670` |
| E8 | `cycle_track` not an asset | `schemas.py` | NMT-001 always "no track" | add enum member + vision field |
| E9 | `asset_conf` findings never get `needs_field_verification` | `_chk_asset_conf` | RSH-003, WZ-002 over-assert | allow `tags:` list in rule YAML passed to `extra_tags` |
| E10 | No context/land-use keyed thresholds | `_threshold` | PD-03/04/05 (2.5 / 3.0 / 4.0 m) cannot be expressed | accept `threshold: {land_use: {commercial: 2.5, ...}}` resolved from `rm.context["land_use"]` or a segment metric |
| E11 | Severity vocabulary | risk.py | `critical` = Catastrophic (multiple deaths). 8 rules use critical for single-VRU hazards. Risk cell is unchanged where likelihood is frequent, but for `probable` it moves Intolerable → High. | adopt the convention in §7.3 of the personas doc: pedestrian struck = Serious (`high`); reserve `critical` for multi-fatality / fall-from-height (open deep drain, dark signal on arterial) |

**Checklist YAML (`irc_sp88_checklist.yaml`).** All 66 item→rule references resolve; no rule is orphaned. Observations: item 41 (kerb ramps & tactile) is `manual` and maps only PED-009 — section 2 supplies PED-014..020 so it can become automated; item 44 maps PRK-001 (a carriageway density rule) — replace with PRK-003 once added; item 49 (crossing behind bus stop) maps PED-005 — replace with BUS-002; item 48 should also carry BUS-003; item 59 (gullies) should carry DRN-002/003 and PAV-008; item 40 should carry PED-021..024, PED-027; item 43 PED-028..031; item 46 TC-004/TC-005; item 63 WZ-003/004; item 32/33 LGT-005/006.

---

## 2. Missing checks for a Right-to-Walk footpath audit

Conventions: same schema as `irc_rules.yaml`; `applies_to` defaults to all classes unless given; KB ids in `standard_ref`; `confidence` follows the KB grade of the governing value. "*needs:*" lists what must exist before the rule can leave `not_assessed`. **Runs today** = no code change required (asset/attribute already produced by `vlm_to_detections` / `vlm_to_metrics`).

Legal hooks used: **MV (Amendment) Act 2019 s.198A** (liability for not following notified standards); **MV Act s.184** (dangerous driving), **s.122** (vehicle left in dangerous position); **MV (Driving) Regulations 2017 reg. 22** (no parking on footpaths, BP-18) and **reg. 16(5)** (25 km/h near schools, SZ-01); **Street Vendors (Protection of Livelihood and Regulation of Street Vending) Act 2014** s.3 & First/Second Schedule (vending / no-vending zones via Town Vending Committee) **[verify section numbers]**; **Rights of Persons with Disabilities Act 2016 s.40–46** and **RPwD Rules 2017 r.15**, which make the **Harmonised Guidelines and Standards for Universal Accessibility in India 2021 (MoHUA/CPWD)** binding on public infrastructure.

### 2.1 Kerb ramps (KB-08, KB-09, PD-13, IN-13; SP:88 items 19 & 41)

```yaml
- id: PED-014
  category: pedestrian
  title: Pedestrian crossing without kerb ramp at footpath edge
  standard_ref: "IRC:103-2012 (kerb ramps at all crossings/corners, IN-13 high, KB-08); Harmonised Guidelines 2021 Cl. on kerb ramps; RPwD Act 2016 s.40-46; IRC:SP:88-2019 Checklist items 19 & 41"
  requirement: "Every marked crossing and every corner of a junction shall have a kerb ramp (slope <= 1:12, width >= 1.2 m) connecting footpath and carriageway, with a flush bottom landing."
  check: {type: asset_requires, asset: zebra_crossing, requires: [kerb_ramp], upstream_m: 12, downstream_m: 12}
  applies_to: [urban_arterial, urban_sub_arterial, urban_collector, urban_local, national_highway, state_highway]
  severity: high
  likelihood: frequent
  users: [persons with disabilities, elderly, pedestrians, children]
  recommendation: "Cut kerb ramps 1:12 (max) and >= 1.2 m wide on both ends of the crossing, flush at the carriageway (0 mm lip), with 300 mm tactile warning band at the top; keep ramps clear of bollards, poles and parked vehicles."
  agency: "ULB"
  confidence: high
# needs: asset kerb_ramp (vision: kerb_ramps[] block, section 3)
```

```yaml
- id: PED-015
  category: pedestrian
  title: Footpath ends / is interrupted without a kerb ramp
  standard_ref: "IRC:103-2012 Cl. 6.1 (continuity, PD-29); KB-08 kerb ramp at every footpath end; Harmonised Guidelines 2021; IRC:SP:88-2019 Checklist item 41"
  requirement: "Where a footpath ends, is interrupted by a side road or drops to carriageway level, a kerb ramp (<= 1:12) shall be provided; wheelchair users shall never face a step."
  check: {type: asset_requires, asset: footpath_end, requires: [kerb_ramp], upstream_m: 8, downstream_m: 8}
  severity: high
  likelihood: frequent
  users: [persons with disabilities, elderly, pedestrians]
  recommendation: "Provide kerb ramp at each footpath termination and both sides of side-road crossings; prefer a continuous table-top across minor side roads (PD-28)."
  agency: "ULB"
  confidence: high
# needs: asset footpath_end emitted when footpath.continuous == false / footpath.ends_here == true (section 3)
```

```yaml
- id: PED-016
  category: pedestrian
  title: Kerb ramp steeper than 1:12
  standard_ref: "IRC:103-2012 (ramp slope <= 1:12 = 8.3 %, flares <= 1:10, KB-08 high); Harmonised Guidelines 2021"
  requirement: "Kerb ramp running slope <= 1:12 (8.3 %); flared sides <= 1:10; landings level."
  check: {type: asset_attr, asset: kerb_ramp, attr: slope_pct, op: ">", threshold: 8.3, tolerance: 1.7}
  severity: medium
  likelihood: frequent
  users: [persons with disabilities, elderly]
  recommendation: "Rebuild ramp to 1:12 or flatter; where footpath height is 150 mm this needs a 1.8 m ramp length or a lowered footpath section."
  agency: "ULB"
  confidence: high
# needs: kerb_ramp.slope_pct (vision estimate; flag 'slope_ok' bool acceptable: use op "==" threshold false on attr slope_ok)
```

```yaml
- id: PED-017
  category: pedestrian
  title: Kerb ramp narrower than 1.2 m
  standard_ref: "IRC:103-2012 (ramp width >= 1.2 m; some copies 0.9 m, KB-09 medium); Harmonised Guidelines 2021 (1.2 m min)"
  requirement: "Kerb ramp clear width >= 1.2 m (absolute minimum 0.9 m)."
  check: {type: asset_attr, asset: kerb_ramp, attr: width_m, op: "<", threshold: 1.2, tolerance: 0.3}
  severity: low
  likelihood: probable
  users: [persons with disabilities]
  recommendation: "Widen ramp to >= 1.2 m, ideally the full crossing width."
  agency: "ULB"
  confidence: medium
# needs: kerb_ramp.width_m
```

```yaml
- id: PED-018
  category: pedestrian
  title: Kerb ramp without tactile warning band
  standard_ref: "IRC:103-2012 (PD-13 high: 300 mm warning tiles at top/bottom of ramps); Harmonised Guidelines 2021 (dome tiles, contrasting colour CC-19); RPwD Rules 2017 r.15"
  requirement: "A 300 mm wide tactile warning (dome) band, colour-contrasting, across the full ramp width at the top of every kerb ramp and before every crossing."
  check: {type: asset_attr, asset: kerb_ramp, attr: tactile_warning, op: "==", threshold: false}
  severity: medium
  likelihood: frequent
  users: [persons with disabilities, pedestrians]
  recommendation: "Lay 300 x 300 mm dome tiles (yellow) in a 300 mm band at the ramp head; connect to the guiding strip."
  agency: "ULB"
  confidence: high
# needs: kerb_ramp.tactile_warning
```

### 2.2 Tactile paving (PD-13, PD-14, CC-19; SP:88 item 41)

```yaml
- id: PED-019
  category: pedestrian
  title: No tactile guiding strip along footpath
  standard_ref: "IRC:103-2012 (PD-14 medium: continuous 300 mm guiding (bar) strip >= 0.6 m from kerb/obstacles); Harmonised Guidelines 2021; RPwD Act 2016 s.40-46"
  requirement: "A continuous, unobstructed 300 mm tactile guiding strip along the pedestrian zone, >= 0.6 m from kerb and obstacles, with warning tiles at decision points."
  check: {type: segment_flag, flag: has_footpath, equals: true, metric_lt: {tactile_guiding_present: 0.5}}
  applies_to: [urban_arterial, urban_sub_arterial, urban_collector, urban_local]
  severity: medium
  likelihood: frequent
  users: [persons with disabilities]
  recommendation: "Install guiding tiles along the footpath centre-line of the pedestrian zone, warning tiles at kerb ramps, bus stops, entrances and hazards; remove furniture from the strip."
  agency: "ULB"
  confidence: medium
# needs: metric tactile_guiding_present (vision: footpath.tactile_guiding = continuous|broken|absent -> 1/0.5/0)
```

```yaml
- id: PED-020
  category: pedestrian
  title: Tactile guiding strip broken / obstructed
  standard_ref: "IRC:103-2012 (PD-14); Harmonised Guidelines 2021"
  requirement: "Guiding strip continuous; not interrupted by poles, covers, vendors, parked vehicles or missing tiles."
  check: {type: segment_metric, metric: tactile_guiding_broken, op: ">", threshold: 0.5}
  severity: low
  likelihood: probable
  users: [persons with disabilities]
  recommendation: "Re-lay missing tiles; re-route strip around fixed obstacles with warning tiles at the deviation."
  agency: "ULB"
  confidence: medium
# needs: metric tactile_guiding_broken (vision: footpath.tactile_guiding == "broken")
```

### 2.3 Footpath height, continuity, both sides, land-use width (PD-08, PD-29, PD-03..05; SP:88 item 40)

*PED-009 fixed to ≤ 150 mm (section 1.4) covers footpath height.*

```yaml
- id: PED-021
  category: pedestrian
  title: Footpath discontinuous (gap, abrupt end, forced onto carriageway)
  standard_ref: "IRC:103-2012 Cl. 6.1 (continuous footpath, PD-29 high); IRC:SP:88-2019 Checklist items 40 & 44"
  requirement: "Footpath shall be continuous along the block, across side roads (table-top or ramps) and past bus stops, trees and utilities; no segment shall force pedestrians onto the carriageway."
  check: {type: segment_flag, flag: footpath_assessed, equals: true, metric_lt: {footpath_continuous: 0.5}}
  applies_to: [urban_arterial, urban_sub_arterial, urban_collector, urban_local, national_highway, state_highway]
  severity: high
  likelihood: frequent
  users: [pedestrians, persons with disabilities, elderly]
  recommendation: "Close the gap at footpath level; where ROW is short provide an at-grade protected walkway (bollards / planters) >= 1.5 m."
  agency: "ULB / Road owning agency"
  confidence: high
# needs: metric footpath_continuous -- the vision field footpath.continuous already exists but is NOT mapped in vlm_to_metrics (one-line fix)
```

```yaml
- id: PED-022
  category: pedestrian
  title: Footpath level dropped at property access (no table-top)
  standard_ref: "IRC:103-2012 (PD-29 high: footpath level continuous across property accesses; vehicle ramp in furniture zone, not in pedestrian zone); Harmonised Guidelines 2021"
  requirement: "At driveways and gates the footpath continues at its own level; the vehicle crosses a ramp located in the furniture/kerb zone. The pedestrian zone shall not dip, step or tilt."
  check: {type: asset_attr, asset: property_access, attr: footpath_continuous, op: "==", threshold: false}
  severity: medium
  likelihood: frequent
  users: [persons with disabilities, elderly, pedestrians]
  recommendation: "Rebuild access as a table-top: vehicle ramp 1:10-1:12 within the 0.5-1.0 m kerb/furniture zone; pedestrian zone level; remove private concrete ramps on the carriageway."
  agency: "ULB / property owner (building bye-laws)"
  confidence: high
# needs: asset property_access with attr footpath_continuous (vision: property_access block)
```

```yaml
- id: PED-023
  category: pedestrian
  title: Footpath on one side only
  standard_ref: "IRC:103-2012 Cl. 6.1 (footpath both sides on urban roads with ROW >= 10 m, PD-01/PD-06); IRC:86-2018 urban cross-sections; IRC:SP:88-2019 Checklist item 40"
  requirement: "Footpaths on both sides of all urban roads (and built-up NH/SH sections) with ROW >= 10 m."
  check: {type: segment_flag, flag: footpath_assessed, equals: true, metric_lt: {footpath_both_sides: 0.5}}
  applies_to: [urban_arterial, urban_sub_arterial, urban_collector, urban_local, national_highway, state_highway]
  severity: high
  likelihood: probable
  users: [pedestrians]
  recommendation: "Construct the missing footpath; until then provide safe crossings to the existing one at <= 100 m spacing."
  agency: "ULB / Road owning agency"
  confidence: high
# needs: metric footpath_both_sides -- vision field footpath.both_sides exists but is NOT mapped in vlm_to_metrics (one-line fix)
```

```yaml
- id: PED-024
  category: pedestrian
  title: Footpath narrower than land-use minimum (commercial frontage 2.5 m / bus stop 3.0 m)
  standard_ref: "IRC:103-2012 Cl. 6.1.5.2 (PD-03 high: 2.5 m commercial / mixed use; PD-04 3.5-4.0 m shopping streets; PD-05 3.0 m at bus stops)"
  requirement: "Clear width >= 2.5 m along commercial frontage; >= 3.0 m at bus stops; 3.5-4.0 m on high-intensity shopping streets."
  check: {type: segment_metric, metric: footpath_width_m, op: "<", threshold: 2.5, tolerance: 0.2, requires_metric: {commercial_frontage: 0.5}}
  applies_to: [urban_arterial, urban_sub_arterial, urban_collector, urban_local]
  severity: medium
  likelihood: probable
  users: [pedestrians]
  recommendation: "Widen the pedestrian zone to 2.5 m (reclaim parking lane / frontage), relocate furniture to the furniture zone."
  agency: "ULB"
  confidence: high
# needs: metric commercial_frontage (vision: footpath.commercial_frontage bool). Bus-stop case handled by BUS-003.
```

### 2.4 Bollards, furniture, utility boxes, headroom (PD-12, PD-30, PD-31, PD-11, LT-13)

```yaml
- id: PED-025
  category: pedestrian
  title: Bollard gap outside 0.9-1.2 m
  standard_ref: "IRC:103-2012 (PD-12: clear gap >= 0.9 m for wheelchairs - high; height 0.9-1.0 m - medium); upper bound 1.2 m to exclude motorised two-wheelers (IRC:103 / ITDP practice)"
  requirement: "Bollards at footpath entries and ramps: clear gap 0.9-1.2 m, height 0.9-1.0 m, contrasting colour with retro-reflective band (CC-17), never across a kerb ramp."
  check: {type: asset_attr, asset: bollard, attr: gap_m, op: outside, threshold: [0.85, 1.25]}
  severity: medium
  likelihood: probable
  users: [persons with disabilities, pedestrians]
  recommendation: "Re-space bollards to 1.0 m clear; remove bollards that block kerb ramps; add reflective bands."
  agency: "ULB"
  confidence: high
# needs: bollard.gap_m (vision: bollards.min_gap_m). COCO 'hydrant' proxy gives presence only.
```

```yaml
- id: PED-026
  category: pedestrian
  title: Electrical transformer / feeder pillar / utility cabinet inside the pedestrian zone
  standard_ref: "IRC:103-2012 (PD-30 high: poles, transformers, utilities prohibited in pedestrian zone; PD-07 utilities in 0.6 m furniture zone; PD-31 setback >= 0.45-0.6 m from kerb); CEA (Measures relating to Safety and Electric Supply) Regulations 2010 (clearances/fencing) [verify]; IRC:SP:88-2019 Checklist item 44"
  requirement: "No transformer, feeder pillar, junction box, telecom cabinet or DISCOM pole within the 1.8 m pedestrian zone; live equipment fenced and not reachable from the walkway."
  check: {type: asset_attr, asset: footpath_obstruction, attr: kind, op: in, threshold: [transformer, feeder_pillar, junction_box, utility_cabinet, open_electrical_box]}
  severity: critical
  likelihood: probable
  users: [pedestrians, children, persons with disabilities]
  recommendation: "Relocate to furniture zone or off-ROW plinth; fence live equipment; immediate closure of open junction boxes; coordinate through ULB road-cut / utility cell."
  agency: "DISCOM / Utility agency / ULB"
  confidence: high
# needs: footpath_obstruction.kind enumerated (vision: footpath_obstructions[].kind, section 3). Runs today only as generic PED-012.
```

```yaml
- id: PED-027
  category: pedestrian
  title: Headroom over footpath below 2.2 m (branches, awnings, sign boards, cables)
  standard_ref: "IRC:103-2012 (PD-11 medium: >= 2.2 m clear headroom; 2.4 m in subways/FOBs); IRC:67-2022 SG-14 (sign bottom >= 2.1 m over footpath); Harmonised Guidelines 2021 (protruding objects)"
  requirement: "Vertical clearance >= 2.2 m over the full pedestrian zone; no objects protruding > 100 mm into the walkway between 0.3 m and 2.2 m height."
  check: {type: segment_flag, flag: has_footpath, equals: true, metric_lt: {footpath_headroom_ok: 0.5}}
  severity: medium
  likelihood: probable
  users: [pedestrians, persons with disabilities]
  recommendation: "Prune branches to 2.2 m, raise/relocate awnings and sign boards, bundle low cables; recurring tree-pruning schedule."
  agency: "ULB horticulture / shop owners / Utility"
  confidence: medium
# needs: metric footpath_headroom_ok (vision: footpath.headroom_obstruction bool -> 0/1). Sign boards partly covered by SGN-003 (urban lower bound 1.9 m).
```

### 2.5 Guardrails and refuges (PD-25, PD-34, PD-15, PD-16, MD-12; SP:88 item 43)

```yaml
- id: PED-028
  category: pedestrian
  title: Pedestrian guardrail height outside 1.0-1.1 m
  standard_ref: "IRC:103-2012 (PD-25 medium: 1.0-1.1 m, set back 0.25 m from kerb, contrasting colour CC-18)"
  requirement: "Guardrail 1.0-1.1 m high, set back 0.25 m from kerb face, painted/reflective, not blocking kerb ramps or sight lines of children."
  check: {type: asset_attr, asset: guardrail, attr: height_m, op: outside, threshold: [0.9, 1.2]}
  severity: low
  likelihood: occasional
  users: [pedestrians, children]
  recommendation: "Replace with 1.0-1.1 m railing; keep lower (0.6-0.9 m) only where sight lines to children matter and the rail is for channelising."
  agency: "ULB"
  confidence: medium
# needs: guardrail.height_m (vision: guardrail.height_m)
```

```yaml
- id: PED-029
  category: pedestrian
  title: Guardrail broken / informal gap / blocking a kerb ramp
  standard_ref: "IRC:103-2012 (PD-25: guardrails must not block kerb ramps; PD-34 low: fencing only where a crossing exists within 100 m); IRC:SP:88-2019 Checklist item 43 (channelise without trapping)"
  requirement: "Guardrails continuous between crossings, with openings only at crossings/kerb ramps; broken sections (informal crossing points) and rails across ramps are deficiencies."
  check: {type: asset_attr, asset: guardrail, attr: condition, op: in, threshold: [broken, informal_gap, blocks_ramp]}
  severity: medium
  likelihood: probable
  users: [pedestrians, persons with disabilities]
  recommendation: "Repair rail; where a gap is used as a desire-line crossing, formalise it with a zebra/refuge instead of re-closing it; open the rail at every kerb ramp."
  agency: "ULB / Traffic police"
  confidence: medium
# needs: guardrail.condition (vision: guardrail.condition = good|broken|informal_gap|blocks_ramp)
```

```yaml
- id: PED-030
  category: pedestrian
  title: Pedestrian refuge island narrower than 1.5 m (absolute 1.2 m)
  standard_ref: "IRC:103-2012 (PD-15 medium: 1.2 m absolute, 1.5 m preferred, 2.0 m for wheelchair/pram; MD-12); IRC:65-2017 RB-11 (2.4 m at roundabout crossings)"
  requirement: "Refuge width >= 1.5 m (2.0 m desirable, 1.2 m absolute minimum) measured in the direction of vehicle travel; length >= crossing width."
  check: {type: asset_attr, asset: refuge_island, attr: width_m, op: "<", threshold: 1.5, tolerance: 0.3}
  severity: high
  likelihood: probable
  users: [pedestrians, persons with disabilities]
  recommendation: "Widen refuge to >= 2.0 m by narrowing lanes at the crossing (3.0-3.25 m), protect nose with bollards and object markers (MK-27)."
  agency: "ULB"
  confidence: medium
# needs: asset refuge_island with width_m -- vision emits only 'median' today; add crossing.refuge_present / refuge_width_m (section 3). Tolerance 0.3 makes the hard fail < 1.2 m.
```

```yaml
- id: PED-031
  category: pedestrian
  title: Refuge / median at crossing without kerb cut or at-grade passage
  standard_ref: "IRC:103-2012 (PD-16 medium: refuge at footpath level with ramps, or cut through at road level); Harmonised Guidelines 2021; IRC:SP:88-2019 Checklist item 19"
  requirement: "The median at a crossing shall be cut through at carriageway level (>= 1.5 m wide) or ramped at <= 1:12 both sides; no 150 mm step, railing or shrub across the crossing path."
  check: {type: asset_attr, asset: refuge_island, attr: kerb_cut, op: "==", threshold: false}
  severity: high
  likelihood: frequent
  users: [persons with disabilities, elderly, pedestrians]
  recommendation: "Cut the median kerb full crossing width, flush with the zebra; add tactile warning at both edges; relocate railing/plants."
  agency: "ULB"
  confidence: medium
# needs: refuge_island.kerb_cut (vision: crossing.refuge_kerb_cut)
```

### 2.6 Crossings: spacing, bus stops, schools, side roads, signals, condition (PD-21, PD-26..28, TS-12, SZ-04, TC-06, MK-15)

*PED-005 (250 m spacing) exists; apply the `alt_assets` engine fix (E3). PED-007 (pedestrian phase) exists.*

```yaml
- id: BUS-002
  category: public_transport
  title: Bus stop without a pedestrian crossing within 50 m
  standard_ref: "IRC:103-2012 (crossings at bus stops, PD-21); IRC:80-2020 (passenger crossing behind the stop); IRC:SP:88-2019 Checklist item 49"
  requirement: "A marked (zebra / signalised / raised) crossing within 50 m of every bus stop, located behind the stop (tail side) so alighting passengers cross behind the bus."
  check: {type: asset_requires, asset: bus_stop, requires: [zebra_crossing, pedestrian_signal, speed_table], upstream_m: 50, downstream_m: 50, min_conf: 0.5}
  applies_to: [urban_arterial, urban_sub_arterial, urban_collector, urban_local, national_highway, state_highway]
  severity: high
  likelihood: probable
  users: [bus passengers, pedestrians]
  recommendation: "Mark a zebra 5-10 m behind the stop with advance sign and lighting; refuge where carriageway > 10 m."
  agency: "ULB / Transport undertaking"
  confidence: medium
# Runs today (bus_stop, zebra_crossing, pedestrian_signal, speed_table are all VLM assets).
```

```yaml
- id: BUS-003
  category: public_transport
  title: Bus shelter / queue inside the footpath clear width
  standard_ref: "IRC:103-2012 (BP-06 medium: shelter >= 0.5 m behind kerb, >= 1.8 m clear width retained behind or through the shelter; PD-05: 3.0 m footpath at stops); IRC:SP:88-2019 Checklist items 44 & 48"
  requirement: "Bus shelters sit in the furniture zone leaving >= 1.8 m continuous clear width; total footpath >= 3.0 m at stops; shelter not blocking kerb ramps or sight lines."
  check: {type: asset_attr, asset: bus_stop, attr: shelter_in_clear_width, op: "==", threshold: true}
  severity: medium
  likelihood: frequent
  users: [pedestrians, bus passengers, persons with disabilities]
  recommendation: "Re-site shelter to the kerb/furniture zone (open side to footpath), or widen footpath to 3.0 m by a bus bulb; remove advertising panels that close the walkway."
  agency: "ULB / Transport undertaking / advertising concessionaire"
  confidence: medium
# needs: bus_stop.shelter_in_clear_width (vision: bus_stop block)
```

```yaml
- id: TC-004
  category: traffic_calming
  title: School zone without a crossing (zebra / raised table) at the gate
  standard_ref: "IRC:SP:32-2023 (SZ-04: zebra, raised table where speed > 30 km/h, hump/rumble before crossing); IRC:99-2018 Cl. 7 & TC-06; IRC:103-2012 PD-28; MV (Driving) Regulations 2017 reg. 16(5) (25 km/h)"
  requirement: "A marked crossing - raised table-top where operating speed > 30 km/h - within 50 m of every school gate, with calming on the approaches."
  check: {type: asset_requires, asset: school_zone, requires: [zebra_crossing, speed_table, pedestrian_signal], upstream_m: 80, downstream_m: 80}
  severity: critical
  likelihood: probable
  users: [children, pedestrians]
  recommendation: "Raised zebra (100-150 mm, ramps 1:10-1:15, PD-28) at the gate, rumble strips 30-50 m before, guardrail along footpath at gate, 25 km/h limit signs."
  agency: "ULB / Traffic police / School"
  confidence: high
# Runs today. Pair with TC-005 below and change existing TC-003 to requires: [sign_school] only (fix for OR logic, E2).
```

```yaml
- id: TC-005
  category: traffic_calming
  title: School zone without 'School Ahead' sign / 25 km/h limit
  standard_ref: "IRC:67-2022 ('School Ahead' cautionary, SG-27); IRC:SP:32-2023 SZ-04; MV (Driving) Regulations 2017 reg. 16(5) & IRC:99-2018 (25 km/h, SZ-01 high)"
  requirement: "'School Ahead' sign at the siting distance (45-110 m) on each approach and a 25 km/h speed-limit sign at the zone entry."
  check: {type: asset_requires, asset: school_zone, requires: [sign_school], upstream_m: 150, downstream_m: 150}
  severity: high
  likelihood: probable
  users: [children, pedestrians]
  recommendation: "Install 'School Ahead' (900 mm) at 45-110 m and 25 km/h mandatory sign at zone start; 'SCHOOL' carriageway text; flashing beacon where feasible (SZ-05)."
  agency: "ULB / Traffic police"
  confidence: high
# Runs today.
```

```yaml
- id: INT-006
  category: intersection
  title: Side-road junction without raised / table-top pedestrian crossing across the minor road
  standard_ref: "IRC:103-2012 (PD-28 medium: raised crossing 100-150 mm flush with footpath, ramps 1:10-1:15, top >= 3 m; PD-29 continuity); IRC:99-2018 TC-06; IRC:SP:41-1994 (small corner radii IN-02)"
  requirement: "Across minor side roads on arterial/collector footpaths, pedestrians continue at footpath level over a raised table (or at minimum a zebra with kerb ramps); corner radii <= 6 m to slow turning vehicles."
  check: {type: asset_requires, asset: side_road_junction, requires: [speed_table, zebra_crossing, kerb_ramp], upstream_m: 15, downstream_m: 15}
  applies_to: [urban_arterial, urban_sub_arterial, urban_collector]
  severity: high
  likelihood: probable
  users: [pedestrians, persons with disabilities]
  recommendation: "Build a continuous footpath / raised table across the side road (ramps for vehicles 1:10-1:15); tighten corner radius; mark zebra on the table."
  agency: "ULB"
  confidence: medium
# needs: asset side_road_junction (vision: context.intersection_type == 'unsignalised' with minor_road == true -> new asset) OR engine attr-filter on asset_requires (E12).
```

```yaml
- id: PED-032
  category: pedestrian
  title: Pedestrian signal head not working / blanked
  standard_ref: "IRC:93-1985 (signal maintenance); IRC:103-2012 TS-12 (pedestrian heads at all signalised junctions with pedestrian movement); IRC:SP:88-2019 Checklist item 21"
  requirement: "Pedestrian red/green man heads operational on every crossing arm; audible/countdown units functional where provided."
  check: {type: asset_attr, asset: pedestrian_signal, attr: working, op: "==", threshold: false}
  severity: high
  likelihood: probable
  users: [pedestrians, persons with disabilities]
  recommendation: "Repair head/controller; verify green-man time = 7 s + crossing length / 1.2 m/s (PD-26) when re-commissioning."
  agency: "Traffic police / ULB electrical"
  confidence: medium
# needs: pedestrian_signal.working (vision: signals.pedestrian_signal_working bool|null)
```

```yaml
- id: PED-033
  category: pedestrian
  title: Pedestrian signal without countdown timer (good practice)
  standard_ref: "IRC:103-2012 (TS-12 / PD-27: countdown recommended, not mandated); IRC:SP:88-2019 Checklist item 21"
  requirement: "Countdown timers recommended on pedestrian phases of arterial junctions and pelican crossings."
  check: {type: asset_attr, asset: traffic_signal, attr: countdown, op: "==", threshold: false, min_conf: 0.6}
  applies_to: [urban_arterial, urban_sub_arterial]
  severity: info
  likelihood: improbable
  users: [pedestrians]
  recommendation: "Add countdown units to pedestrian heads at next signal upgrade."
  agency: "Traffic police / ULB"
  confidence: medium
# Runs today (traffic_signal.countdown attribute is already captured by vlm_to_detections).
```

```yaml
- id: MRK-008
  category: markings
  title: Zebra crossing faded / barely visible
  standard_ref: "IRC:35-2015 (MK-15; in-service re-marking trigger MK-33); KB hard-fail set: zebra faded < 50 % visible; IRC:SP:88-2019 Checklist items 29 & 65"
  requirement: "Zebra stripes fully visible by day and retro-reflective by night (white RL >= 100 mcd/m2/lx in service); re-mark when < 50 % of stripe area remains."
  check: {type: asset_attr, asset: zebra_crossing, attr: condition, op: in, threshold: [faded, absent]}
  severity: medium
  likelihood: probable
  users: [pedestrians]
  recommendation: "Re-mark with 2.5 mm thermoplastic + glass beads (MK-34); add road studs both edges (PD-20)."
  agency: "ULB / Traffic police"
  confidence: high
# Runs today (zebra_condition attribute is already captured).
```

### 2.7 Drainage, covers, gratings, tree pits (DR-13, DR-15, DR-19, PV-26, PD-32)

```yaml
- id: DRN-002
  category: drainage
  title: Drain grating / tree-pit grating slots wider than 13 mm
  standard_ref: "IRC:SP:50-2013 (DR-13 medium: openings <= 13-25 mm); IRC:103-2012 / Harmonised Guidelines 2021 (PD-32: grating openings <= 13 mm); IRC:SP:88-2019 Checklist item 59"
  requirement: "Gratings within the footpath, at crossings and on cycle tracks: slot width <= 13 mm, flush with the surface."
  check: {type: asset_attr, asset: drain_grating, attr: slot_width_mm, op: ">", threshold: 13, tolerance: 3}
  severity: medium
  likelihood: probable
  users: [persons with disabilities, pedestrians, cyclists]
  recommendation: "Replace with narrow-slot (<= 13 mm) or perforated covers; or route the pedestrian zone off the grating."
  agency: "ULB drainage wing"
  confidence: medium
# needs: asset drain_grating with slot_width_mm (vision: drainage.grating_slot_width_ok bool acceptable -> op "==" false)
```

```yaml
- id: DRN-003
  category: drainage
  title: Grating slots parallel to direction of travel (wheel / cane / heel trap)
  standard_ref: "IRC:SP:50-2013 (DR-13: slots perpendicular to travel, cycle-safe); Harmonised Guidelines 2021 (PD-32)"
  requirement: "Elongated grating slots shall run perpendicular to the dominant direction of pedestrian / cycle travel."
  check: {type: asset_attr, asset: drain_grating, attr: slots_parallel_to_travel, op: "==", threshold: true}
  severity: medium
  likelihood: probable
  users: [cyclists, persons with disabilities, pedestrians]
  recommendation: "Rotate or replace grating; use mesh pattern on cycle tracks and crossings."
  agency: "ULB drainage wing"
  confidence: medium
# needs: drain_grating.slots_parallel_to_travel
```

```yaml
- id: PAV-008
  category: pavement
  title: Manhole / utility cover not flush (raised or sunken > 6 mm) on carriageway or footpath
  standard_ref: "IRC:SP:50-2013 (PV-26: covers flush +/- 6 mm, heavy duty D400 in carriageway); IRC:SP:88-2019 Checklist item 55; Harmonised Guidelines 2021 (PD-33: footpath level difference <= 6 mm)"
  requirement: "All covers, frames and inlets flush with the surrounding surface (+/- 6 mm); no rocking covers; no raised chamber in the pedestrian zone."
  check: {type: asset_attr, asset: manhole, attr: flush, op: "==", threshold: false}
  severity: high
  likelihood: probable
  users: [motorcyclists, pedestrians, persons with disabilities, cyclists]
  recommendation: "Reset frame to grade on mortar/polymer bedding; on footpaths rebuild surrounding pavers to the cover level."
  agency: "Utility agency / ULB"
  confidence: medium
# needs: manhole.flush (vision: hazards type 'raised_cover' / 'sunken_cover' or drainage.manhole_flush). 'manhole' is already a DAMAGE_ASSETS detector class (presence only).
```

```yaml
- id: PED-034
  category: pedestrian
  title: Construction material / debris / garbage dumped on footpath
  standard_ref: "IRC:103-2012 (PD-30 high: obstructions prohibited in pedestrian zone); IRC:SP:55-2014 Cl. 4 (housekeeping); Solid Waste Management Rules 2016 r.4 (no littering of public spaces) [verify]; IRC:SP:88-2019 Checklist items 44 & 52"
  requirement: "No building material, excavated spoil, garbage heaps or discarded furniture within the footpath clear width."
  check: {type: asset_attr, asset: debris, attr: where, op: "==", threshold: footpath, min_conf: 0.4}
  severity: high
  likelihood: frequent
  users: [pedestrians, persons with disabilities]
  recommendation: "Remove within 24 h; recover cost from the builder / road-cut permit holder; designate material storage off the walkway."
  agency: "ULB / Contractor"
  confidence: high
# Runs today (VLM hazards carry 'where'); PAV-007 keeps the carriageway case.
```

```yaml
- id: PED-035
  category: pedestrian
  title: Ponding / slippery surface on footpath
  standard_ref: "IRC:103-2012 (footpath surface non-slip, well drained; cross slope 1.5-2.5 % PD-09/DR-08); Harmonised Guidelines 2021 (PD-33 non-slip); IRC:SP:50-2013; IRC:SP:88-2019 Checklist item 57 (DR-18)"
  requirement: "Footpath drains to the kerb/drain without ponding; surface slip-resistant when wet (no polished stone, algae or loose tiles)."
  check: {type: asset_attr, asset: waterlogging, attr: where, op: "==", threshold: footpath, min_conf: 0.4}
  severity: medium
  likelihood: probable
  users: [pedestrians, elderly, persons with disabilities]
  recommendation: "Correct cross-fall, add inlets at low points, replace polished tiles with textured pavers (SRT >= 45 wet)."
  agency: "ULB"
  confidence: medium
# needs: waterlogging emitted with where=footpath (vision: footpath.ponding bool, footpath.surface_slippery bool -> hazards entries). Carriageway waterlogging is a bool today without 'where'.
```

```yaml
- id: PED-036
  category: pedestrian
  title: Open tree pit / missing tree grating in footpath
  standard_ref: "IRC:103-2012 (PD-32 medium: tree pits flush, grating openings <= 13 mm; PD-07 trees in furniture zone); Harmonised Guidelines 2021; IRC:SP:88-2019 Checklist item 40"
  requirement: "Tree pits within or adjacent to the pedestrian zone shall be covered with a flush grating or raised kerb-edged planter; no open pits or exposed roots in the walkway."
  check: {type: asset_conf, asset: tree_pit_open, min_conf: 0.45}
  severity: medium
  likelihood: probable
  users: [pedestrians, persons with disabilities, elderly]
  recommendation: "Fit cast-iron / FRP tree grates flush with pavers, or convert to a continuous planting strip in the furniture zone."
  agency: "ULB horticulture"
  confidence: medium
# needs: asset tree_pit_open (vision: footpath_obstructions[].kind == open_tree_pit)
```

### 2.8 Encroachment, vending, parking, private ramps (BP-18, BP-20, BP-21, PD-29; SP:88 items 44, 50, 52)

```yaml
- id: ENC-001
  category: encroachment
  title: Vending inside the pedestrian zone / outside a designated vending zone
  standard_ref: "Street Vendors (Protection of Livelihood and Regulation of Street Vending) Act 2014 s.3 & Schedules (vending / no-vending zones by Town Vending Committee) [verify]; IRC:103-2012 (BP-20 high: encroachment reducing clear width below 1.8 m; BP-21: vending in furniture zone only, not within 50 m of junction / 100 m of school gate - low); IRC:SP:88-2019 Checklist item 52"
  requirement: "Vending permitted only in demarcated vending zones in the furniture zone with >= 1.8 m pedestrian zone retained; not on kerb ramps, crossings, bus stops or within junction sight triangles."
  check: {type: asset_attr, asset: hawker_encroachment, attr: where, op: "==", threshold: footpath, min_conf: 0.5}
  severity: medium
  likelihood: frequent
  users: [pedestrians, persons with disabilities]
  recommendation: "Demarcate vending zones (TVC) that keep 1.8 m clear; relocate vendors from ramps, crossings and junction corners rather than evict; enforce no-vending zones."
  agency: "ULB (Town Vending Committee) / Traffic police"
  confidence: medium
# Runs today (hazards 'hawker'/'encroachment' carry 'where'). PRK-002 keeps the generic case; set PRK-002 min_conf higher or restrict to where != footpath to avoid double counting.
```

```yaml
- id: PRK-003
  category: parking
  title: Vehicle parked on the footpath
  standard_ref: "MV (Driving) Regulations 2017 reg. 22 (no parking on footpaths / cycle tracks, BP-18 high); MV Act 1988 s.122 & s.177; IRC:SP:12-2015; IRC:103-2012 PD-30; IRC:SP:88-2019 Checklist items 44 & 50"
  requirement: "No motor vehicle (including two-wheelers) parked wholly or partly on the footpath, kerb ramp or tactile strip."
  check: {type: asset_attr, asset: footpath_obstruction, attr: kind, op: in, threshold: [parked_car, parked_two_wheeler, parked_auto, parked_vehicle]}
  severity: high
  likelihood: frequent
  users: [pedestrians, persons with disabilities]
  recommendation: "Bollards (1.0 m gap) at footpath edge / entries, raise kerb to 150 mm, marked on-street bays, towing drives; no-parking kerb (yellow, KB-07)."
  agency: "Traffic police / ULB"
  confidence: high
# needs: footpath_obstruction.kind. Today vlm_to_detections already converts parked_vehicle-on-footpath to footpath_obstruction but drops the kind -> carry hz['type'] into attributes['kind'] (one-line fix) and this rule runs.
```

```yaml
- id: PED-037
  category: pedestrian
  title: Private ramp / shop extension / stall built across the footpath
  standard_ref: "IRC:103-2012 (PD-29 high: vehicle ramps in furniture zone, not pedestrian zone; PD-30 structures prohibited); municipal building bye-laws (projection over footpath) [verify]; IRC:SP:88-2019 Checklist item 52"
  requirement: "No private concrete ramps, steps, platforms, shop displays or permanent stalls in the pedestrian zone; building projections >= 2.2 m above footpath."
  check: {type: asset_attr, asset: footpath_obstruction, attr: kind, op: in, threshold: [private_ramp, shop_extension, steps, permanent_stall, hoarding]}
  severity: high
  likelihood: frequent
  users: [pedestrians, persons with disabilities]
  recommendation: "Demolish/remove under municipal encroachment powers; rebuild access as table-top in the kerb zone (PED-022)."
  agency: "ULB (encroachment / building department)"
  confidence: high
# needs: footpath_obstruction.kind
```

### 2.9 Work zones affecting pedestrians (WZ-21, WZ-24, WZ-19; SP:88 item 63)

```yaml
- id: WZ-003
  category: work_zone
  title: Work zone without a protected pedestrian route (>= 1.2 m)
  standard_ref: "IRC:SP:55-2014 (WZ-21 medium: continuous pedestrian route >= 1.2 m, 1.5 m desirable, barricaded, ramps 1:12); IRC:103-2012; MV Act 2019 s.198A; IRC:SP:88-2019 Checklist item 63"
  requirement: "Where works occupy the footpath, a continuous, barricaded, lit alternative route >= 1.2 m wide with ramps <= 1:12 shall be provided; pedestrians shall not be diverted onto live traffic lanes unprotected."
  check: {type: asset_attr, asset: work_zone, attr: pedestrian_route, op: in, threshold: [none, unprotected]}
  severity: critical
  likelihood: probable
  users: [pedestrians, persons with disabilities, workers]
  recommendation: "Provide covered/barricaded walkway (water-filled barriers or hard fencing) >= 1.2 m, 'Footpath closed - use other side' signs at the previous crossing, night lamps every 10-12 m (WZ-19)."
  agency: "Contractor / Utility agency / ULB road-cut cell"
  confidence: medium
# needs: work_zone.pedestrian_route (vision: work_zone.pedestrian_route = protected|unprotected|none)
```

```yaml
- id: WZ-004
  category: work_zone
  title: Open trench / excavation not barricaded
  standard_ref: "IRC:SP:55-2014 (WZ-24 high: trench fenced with >= 1.0 m barricade both sides, lit at night; plates over trench on carriageway); IRC:98 (utility trenches); MV Act 2019 s.198A"
  requirement: "Every excavation fully enclosed by >= 1.0 m retro-reflective barricades with warning lamps; never left open and unfenced, especially overnight."
  check: {type: asset_attr, asset: construction, attr: barricaded, op: "==", threshold: false, min_conf: 0.5}
  severity: critical
  likelihood: probable
  users: [pedestrians, persons with disabilities, motorcyclists, children]
  recommendation: "Barricade immediately; backfill/plate within permit period; penalty under road-cut permit conditions."
  agency: "Utility agency / ULB road-cut cell"
  confidence: high
# needs: construction.barricaded (vision: work_zone.trench_barricaded). Replaces the un-attributed WZ-002 (section 1.7).
```

```yaml
- id: SGN-010
  category: signs
  title: Footpath closure / diversion without pedestrian guidance signs
  standard_ref: "IRC:SP:55-2014 (WZ-18 signs; WZ-21 pedestrian route); IRC:67-2022 informatory signs; IRC:SP:88-2019 Checklist item 63"
  requirement: "Where a footpath is closed, 'Footpath closed ahead - cross here' signs are placed at the last crossing before the closure, and the diversion is signed at eye level without obstructing the remaining width."
  check: {type: asset_requires, asset: work_zone, requires: [sign_pedestrian_diversion, sign_informatory], upstream_m: 60, downstream_m: 10}
  severity: medium
  likelihood: probable
  users: [pedestrians, persons with disabilities]
  recommendation: "Install yellow-background pedestrian diversion signs per IRC:SP:55 at the upstream crossing and at the closure."
  agency: "Contractor / ULB"
  confidence: medium
# needs: asset sign_pedestrian_diversion (vision: signs[].type adds 'pedestrian_diversion'); runs today in degraded form via sign_informatory.
```

### 2.10 Lighting and night visibility on footpaths (LT-05, LT-08, LT-10, LT-11, LT-16, CC-17/18)

```yaml
- id: LGT-005
  category: lighting
  title: Footpath unlit at night
  standard_ref: "IS 1944 Pt.2 (Group C residential >= 4 lux, LT-05; footpath/pedestrian lighting mounting 4-6 m, LT-10); NBC 2016 Part 8 Sec.1 (outdoor pedestrian areas) [verify lux value]; IRC:103-2012 Cl. on lighting; IRC:SP:88-2019 Checklist items 32 & 65"
  requirement: "Footpaths in built-up areas illuminated at night (>= 4 lux residential, higher on commercial streets), without dark patches between poles, with crossings at 1.5x road level (LT-08)."
  check: {type: segment_flag, flag: is_night, equals: true, metric_lt: {footpath_luma: 35}}
  applies_to: [urban_arterial, urban_sub_arterial, urban_collector, urban_local, national_highway, state_highway]
  severity: high
  likelihood: probable
  users: [pedestrians, persons with disabilities]
  recommendation: "Add pedestrian-scale luminaires (4-6 m) on the footpath side, trim trees shading luminaires, replace failed lamps (> 10 % out = fail, LT-16); lux-meter verification."
  agency: "ULB electrical / DISCOM"
  confidence: medium
# needs: metric footpath_luma (classical: mean luma of the footpath mask in night frames; walk mode: central band of the frame) or VLM footpath.lit_at_night bool -> footpath_luma proxy 0/100.
```

```yaml
- id: LGT-006
  category: lighting
  title: Street-light spacing along footpath exceeds 50 m / no luminaires on segment
  standard_ref: "IS 1944 Pt.1 (LT-11 medium: spacing/mounting-height <= 3-3.5, typical 25-35 m urban; LT-13 poles outside pedestrian zone); IRC:SP:88-2019 Checklist item 32"
  requirement: "Luminaires at <= 3.5 x mounting height (about 30-35 m on 10 m poles; 15-20 m for 4-6 m pedestrian poles) continuously along footpaths in built-up areas."
  check: {type: spacing, asset: street_light, max_gap_m: 50, min_length_m: 200}
  applies_to: [urban_arterial, urban_sub_arterial, urban_collector, urban_local]
  severity: medium
  likelihood: probable
  users: [pedestrians]
  recommendation: "Infill poles to design spacing; prioritise crossings, bus stops and footpath ends (LT-16)."
  agency: "ULB electrical"
  confidence: medium
# Runs today in daylight (street_light assets come from VLM roadside.street_lights and classical 'pole'); gaps tagged needs_field_verification by the engine.
```

```yaml
- id: PED-038
  category: pedestrian
  title: Bollards / guardrails / kerb at crossing without night visibility (reflective band, kerb paint)
  standard_ref: "IRC:103-2012 (CC-17 bollards contrasting with >= 50 mm reflective band; CC-18 guardrails contrasting with reflectors); IRC:35-2015 (KB-05 kerb painting black/white 500 mm; KB-06 island noses black/yellow); IRC:SP:88-2019 Checklist item 65"
  requirement: "Bollards, guardrail ends, refuge noses and kerbs at crossings painted/retro-reflective so pedestrians and refuges are visible to drivers at night."
  check: {type: asset_attr, asset: bollard, attr: reflective, op: "==", threshold: false}
  severity: low
  likelihood: occasional
  users: [pedestrians, motorcyclists]
  recommendation: "Add Type IV/XI reflective bands to bollards and rail ends; paint refuge/kerb noses black-yellow (KB-06); object markers (MK-27)."
  agency: "ULB"
  confidence: medium
# needs: bollard.reflective (vision: bollards.reflective). Extend with refuge_island.nose_marked when that asset exists.
```

### 2.11 Summary of the 41 drafted rules

| Rule | Topic | Runs today? | Blocked on |
|---|---|---|---|
| PED-014 | kerb ramp at crossing | no | asset `kerb_ramp` |
| PED-015 | kerb ramp at footpath end | no | asset `footpath_end` |
| PED-016 / 017 / 018 | ramp slope / width / tactile | no | `kerb_ramp` attrs |
| PED-019 / 020 | tactile guiding present / broken | no | metric from `footpath.tactile_guiding` |
| PED-021 | footpath continuity | **map only** | `footpath.continuous` → `vlm_footpath_continuous` |
| PED-022 | table-top at property access | no | asset `property_access` |
| PED-023 | both sides | **map only** | `footpath.both_sides` → metric |
| PED-024 | land-use width 2.5 m | no | metric `commercial_frontage` |
| PED-025 | bollard gap | no | `bollard.gap_m` |
| PED-026 | transformer / cabinet in walkway | no | `footpath_obstruction.kind` |
| PED-027 | headroom 2.2 m | no | metric `footpath_headroom_ok` |
| PED-028 / 029 | guardrail height / condition | no | `guardrail` attrs |
| PED-030 / 031 | refuge width / kerb cut | no | asset `refuge_island` + attrs |
| PED-032 | ped signal not working | no | `pedestrian_signal.working` |
| PED-033 | countdown | **yes** | — |
| PED-034 | debris on footpath | **yes** | — |
| PED-035 | ponding on footpath | no | `waterlogging.where` |
| PED-036 | open tree pit | no | asset `tree_pit_open` |
| PED-037 | private ramp / shop extension | no | `footpath_obstruction.kind` |
| PED-038 | reflective bollards | no | `bollard.reflective` |
| BUS-002 | crossing at bus stop | **yes** | — |
| BUS-003 | shelter in clear width | no | `bus_stop.shelter_in_clear_width` |
| TC-004 / TC-005 | school crossing / school sign | **yes** | — (plus TC-003 narrowed) |
| INT-006 | table-top at side road | no | asset `side_road_junction` |
| MRK-008 | zebra faded | **yes** | — |
| DRN-002 / 003 | grating slot / orientation | no | asset `drain_grating` |
| PAV-008 | cover not flush | no | `manhole.flush` |
| ENC-001 | vending in pedestrian zone | **yes** | — |
| PRK-003 | parking on footpath | **map only** | carry hazard `type` into `kind` |
| WZ-003 / WZ-004 | pedestrian route / trench barricaded | no | `work_zone.pedestrian_route`, `construction.barricaded` |
| SGN-010 | diversion signs | degraded | asset `sign_pedestrian_diversion` |
| LGT-005 | footpath unlit | no | metric `footpath_luma` |
| LGT-006 | light spacing | **yes** (daylight) | — |

Items that remain **manual** (no camera-only check is credible): pedestrian green time (PD-26), footpath cross-slope and ramp landings (PD-09/10), slip resistance measurement (MK-37/PV-15), lux levels (LT-01..05, lux meter), PV² signal warrant (PD-22), guardrail "trapping" judgement beyond condition.

---

## 3. Vision checklist schema gaps (`CHECKLIST_SCHEMA` in `vlm/claude_vision.py`)

### 3.1 Fields already in the schema but never used downstream

| Field | Captured as | Used by a rule? | Action |
|---|---|---|---|
| `footpath.both_sides` | nothing (not in `vlm_to_metrics`) | no | map → `vlm_footpath_both_sides` (0/1) → PED-023 |
| `footpath.continuous` | nothing | no | map → `vlm_footpath_continuous` → PED-021; emit `footpath_end` asset when false |
| `signals.countdown` | `traffic_signal.countdown` attr | no | PED-033 |
| `traffic_calming.hump_signed` | `speed_hump.signed` attr | no | add fallback to SGN-001 (attr check when no sign asset seen) |
| `context.work_zone_signed` | `work_zone.signed` attr | no | fallback for WZ-001 |
| `context.lighting_adequate` | `vlm_lighting_adequate` metric | no | night fallback for LGT-001 when `road_luma` missing |
| `markings.condition` | `vlm_markings_faded` | no | new MRK rule (faded lines, MK-33) |
| `markings.zebra_condition` | `zebra_crossing.condition` attr | no | MRK-008 |
| `carriageway.edge_drop`, `surface_condition` | nothing | no | SH-17 / PV-14 rule (drive mode) |
| `roadside.rigid_objects_near_edge`, `trees_in_clear_zone` | nothing | no | RSH-001 fallback when `lateral_offset_m` not measurable |
| `counts.pedestrians_on_footpath` | nothing | no | exposure weighting for likelihood (E11) |
| `hazards[].severity` | `vlm_severity` attr | no | could drive `severity_by_attr` |

### 3.2 Fields to add (proposed JSON, same style as the existing schema)

```python
"footpath": {  # extend existing block
    "present": "bool", "both_sides": "bool", "side_assessed": "left|right|both",
    "clear_width_m": "number|null", "clear_width_at_narrowest_m": "number|null",
    "obstructed": "bool", "kerb_height_m": "number|null", "continuous": "bool", "ends_here": "bool",
    "surface": "pavers|concrete|bitumen|tiles|earth|mixed", "surface_condition": "good|uneven|broken|null",
    "surface_slippery": "bool|null", "ponding": "bool", "level_difference_mm": "number|null",
    "headroom_obstruction": "bool", "tactile_guiding": "continuous|broken|absent|null",
    "tactile_warning_at_crossing": "bool|null", "commercial_frontage": "bool",
    "lit_at_night": "bool|null", "pedestrians_forced_onto_carriageway": "bool",
},
"kerb_ramps": [{"location": "crossing|footpath_end|property_access|median|bus_stop",
                "slope_ok": "bool|null", "slope_pct": "number|null", "width_m": "number|null",
                "tactile_warning": "bool", "flush_at_bottom": "bool|null",
                "blocked_by": "none|parked_vehicle|bollard|guardrail|vendor|pole", "side": "left|right",
                "bbox": "[x1,y1,x2,y2]"}],
"footpath_obstructions": [{"kind": "pole|tree|transformer|feeder_pillar|junction_box|utility_cabinet|open_electrical_box|signpost|bus_shelter|hoarding|parked_car|parked_two_wheeler|parked_auto|hawker|shop_extension|private_ramp|steps|permanent_stall|construction_material|debris|garbage|open_tree_pit|open_drain|raised_cover|sunken_cover|guardrail|other",
                           "residual_clear_width_m": "number|null", "bbox": "[x1,y1,x2,y2]", "note": "string"}],
"crossing": {"present": "bool", "type": "zebra|signalised|raised_table|refuge_only|informal|none",
             "zebra_condition": "good|faded|absent|null", "studs": "bool|null", "blinker": "bool|null",
             "refuge_present": "bool", "refuge_width_m": "number|null", "refuge_kerb_cut": "bool|null",
             "kerb_ramps_both_ends": "bool|null", "lit": "bool|null"},
"signals": {"present": "bool", "working": "bool|null", "pedestrian_signal": "bool",
            "pedestrian_signal_working": "bool|null", "countdown": "bool", "audible": "bool|null"},
"bollards": {"present": "bool", "min_gap_m": "number|null", "height_m": "number|null",
             "reflective": "bool|null", "across_kerb_ramp": "bool|null"},
"guardrail": {"present": "bool", "height_m": "number|null",
              "condition": "good|broken|informal_gap|blocks_ramp|null"},
"drainage": {"open_drain_in_footpath": "bool", "cover_missing": "bool", "grating_present": "bool",
             "grating_slot_width_ok": "bool|null", "grating_slots_parallel_to_travel": "bool|null",
             "manhole_flush": "bool|null"},
"bus_stop": {"present": "bool", "shelter": "bool", "shelter_in_clear_width": "bool|null",
             "footpath_behind_shelter_m": "number|null", "boarding_kerb_ok": "bool|null"},
"property_access": {"present": "bool", "footpath_continuous_across": "bool|null",
                    "ramp_in_pedestrian_zone": "bool|null"},
"work_zone": {"present": "bool", "signed": "bool|null", "trench_open": "bool", "trench_barricaded": "bool|null",
              "pedestrian_route": "protected|unprotected|none|null", "route_width_m": "number|null",
              "diversion_sign": "bool|null", "night_lamps": "bool|null"},
"context": {... existing ..., "minor_road_junction": "bool", "land_use": "residential|commercial|mixed|institutional|industrial|open",
            "school_gate_visible": "bool", "cycle_track": "bool"},
```

Also add to `signs[].type`: `pedestrian_diversion`, `no_parking`, `hospital`.

### 3.3 Mapping to assets / metrics (what `vlm_to_detections` / `vlm_to_metrics` should emit)

| Vision field | Emit | Attributes | Feeds |
|---|---|---|---|
| `kerb_ramps[]` | asset `kerb_ramp` (new `AssetType`) | `slope_pct`, `slope_ok`, `width_m`, `tactile_warning`, `location`, `blocked_by` | PED-014..018, INT-006 |
| `footpath.ends_here` / `continuous == false` | asset `footpath_end` (new) + metric `vlm_footpath_continuous` | — | PED-015, PED-021 |
| `footpath.both_sides` | metric `vlm_footpath_both_sides` | — | PED-023 |
| `footpath.tactile_guiding` | metrics `vlm_tactile_guiding_present` (1 / 0.5 / 0), `vlm_tactile_guiding_broken` | — | PED-019/020 |
| `footpath.headroom_obstruction` | metric `vlm_footpath_headroom_ok` (inverse) | — | PED-027 |
| `footpath.commercial_frontage`, `context.land_use` | metric `vlm_commercial_frontage`; `rm.context["land_use"]` | — | PED-024, E10 |
| `footpath.ponding` / `surface_slippery` | asset `waterlogging` with `where=footpath` / asset `footpath_slippery` | — | PED-035 |
| `footpath.lit_at_night` | metric `vlm_footpath_luma` proxy (100 / 0) when `road_luma` unavailable | — | LGT-005 |
| `footpath_obstructions[]` | asset `footpath_obstruction` | **`kind`**, `residual_clear_width_m`, `where=footpath` | PED-012, PED-026, PED-037, PRK-003, PED-036 (kind `open_tree_pit` → asset `tree_pit_open`) |
| `crossing.refuge_*` | asset `refuge_island` (exists in enum, never emitted) | `width_m`, `kerb_cut` | PED-006, PED-030/031 |
| `crossing.type == raised_table` | asset `speed_table` | `at_crossing=true` | INT-006, TC-004 |
| `signals.pedestrian_signal_working` | attr on `pedestrian_signal` | `working` | PED-032 |
| `bollards` | asset `bollard` | `gap_m`, `height_m`, `reflective`, `across_kerb_ramp` | PED-025, PED-038, PED-013 |
| `guardrail` | asset `guardrail` | `height_m`, `condition` | PED-028/029 |
| `drainage.*` | asset `drain_grating` (new) / `manhole` | `slot_width_ok`, `slots_parallel_to_travel`, `flush` | DRN-002/003, PAV-008 |
| `bus_stop.*` | asset `bus_stop` | `shelter_in_clear_width`, `footpath_behind_shelter_m` | BUS-003 |
| `property_access` | asset `property_access` (new) | `footpath_continuous`, `ramp_in_pedestrian_zone` | PED-022 |
| `work_zone.*` | asset `work_zone` / `construction` | `pedestrian_route`, `barricaded`, `night_lamps` | WZ-003/004 |
| `context.minor_road_junction` | asset `side_road_junction` (new) | — | INT-006 |
| `context.cycle_track` | asset `cycle_track` (new) per-segment count | — | NMT-001 (bug E8) |
| `signs[].type == pedestrian_diversion` | asset `sign_pedestrian_diversion` (new) | — | SGN-010 |

New `AssetType` members needed: `KERB_RAMP`, `FOOTPATH_END`, `TACTILE_PAVING` (optional, if tactile is to be geo-located), `DRAIN_GRATING`, `TREE_PIT_OPEN`, `PROPERTY_ACCESS`, `SIDE_ROAD_JUNCTION`, `CYCLE_TRACK`, `SIGN_PEDESTRIAN_DIVERSION`, `FOOTPATH_SLIPPERY`. Add them to `VLM_ASSETS` automatically (it is derived from the enum) so capability gating keeps working.

`SYSTEM` prompt additions (so the VLM judges against the right numbers): kerb ramp ≤ 1:12 and ≥ 1.2 m; tactile 300 mm band; footpath height ≤ 150 mm; bollard gap 0.9–1.2 m; headroom 2.2 m; refuge ≥ 1.5 m; grating slots ≤ 13 mm; pedestrian route in works ≥ 1.2 m. In **walk mode** the prompt should also state that the camera is on the footpath and ask for `clear_width_at_narrowest_m` of the strip directly ahead.

---

## 4. Prioritised list — what to implement first for a credible Right-to-Walk audit

| # | Item | Why first |
|---|---|---|
| 1 | **Fix PED-009 to ≤ 150 mm** (section 1.4) and **PED-001/002 clause refs** | The two numbers every Indian footpath audit is judged on (PD-01 1.8 m, PD-08 150 mm, both KB-high and in the hard-fail set §18); the current 220 mm band passes non-compliant kerbs. Zero code. |
| 2 | **Map `footpath.continuous` and `footpath.both_sides`** → PED-021, PED-023 | Two one-line changes in `vlm_to_metrics`; continuity and both-sides are the first two questions of SP:88 item 40 and of every NGO footpath checklist. |
| 3 | **Carry hazard `type` into `footpath_obstruction.kind`** → PRK-003, PED-026, PED-037 | One-line change; turns the generic "obstruction" into agency-assignable findings (DISCOM vs Traffic police vs ULB encroachment cell), which is what the DRSC action table needs (personas §4.9). |
| 4 | **Kerb ramps block (`kerb_ramps[]`) + `kerb_ramp` asset** → PED-014..018 | Accessibility is the legal core of Right-to-Walk (RPwD Act s.40–46, Harmonised Guidelines 2021); SP:88 item 41 is currently `manual`. Highest-value new vision field. |
| 5 | **Enable the 8 "runs today" rules**: PED-033, PED-034, BUS-002, TC-004/005, MRK-008, ENC-001, LGT-006 (9 with PRK-003 after #3) | Immediate coverage gain with no model work; TC-004/005 also repair the OR-logic hole in TC-003 (E2). |
| 6 | **Tactile paving (`footpath.tactile_guiding`, `tactile_warning`)** → PED-019/020, PED-018 | Second pillar of accessibility; cheap for a VLM to see (yellow contrast, CC-19). |
| 7 | **Engine E1 (requires_metric at the asset's segment)** and **E3 (`spacing` alt_assets)** | PED-006 and PED-005 are the two headline crossing rules and both currently over-report; credibility with auditors depends on low false-positive rates on exactly these. |
| 8 | **Refuge island emission (`crossing.refuge_*`)** → PED-006 (real), PED-030/031 | `refuge_island` exists in the enum but is never produced; PED-006 today only works via `median`. Refuge width 1.5–2 m is the single most-cited pedestrian fatality factor on wide urban arterials. |
| 9 | **Work-zone pedestrian route / trench barricading attrs** → WZ-003/004, narrow WZ-002 | Open trenches are the recurring fatal-fall story in Indian cities; the current WZ-002 fires on every construction site (critical/frequent) and will be ignored as noise. |
| 10 | **Footpath lighting (`footpath_luma` or `lit_at_night`)** → LGT-005 | Night-walk audits are mandatory in SP:88 (item 65); the tool has carriageway luma but nothing for the footpath. |
| 11 | **Bollard gap / reflectivity attrs** → PED-025, PED-038, better PED-013 | Bollards are the recommended remedy in five existing rules; the tool should be able to audit its own recommendation. |
| 12 | **Headroom 2.2 m** → PED-027 | Trivial vision field; high frequency in Indian streets (branches, awnings, cables); SP:88 item 40 asks "adequate height". |
| 13 | **Grating slot / orientation + cover flush** → DRN-002/003, PAV-008 | Completes SP:88 items 55 & 59 which are only half-covered; wheelchair/cane/heel traps are a recurring Harmonised-Guidelines non-compliance. |
| 14 | **Land-use width (commercial 2.5 m / bus stop 3.0 m)** → PED-024, BUS-003, E10 | Without it the tool under-reports on exactly the market streets where Right-to-Walk campaigns run. |
| 15 | **Severity vocabulary clean-up (E11)** + `tags:` for `asset_conf` rules (E9) | Keeps the IRC:SP:88 risk matrix defensible when a certified auditor signs the report (personas §4.1: "zero missed Essential, but no inflated Essential either"). |

---

## Appendix A — Edition / citation notes for the whole rule base

| Code cited in rules | KB current edition | Action |
|---|---|---|
| IRC:103-2012 | 2012 per KB §0; personas doc §6.7 says 2022 | Resolve against IRC 2026 catalogue (KB source list) before release; clause numbers should move to the 6.1.x scheme the KB uses (**[verify]**). |
| IRC:80-1981 (BUS-001) | **IRC:80-2020** | Update ref. |
| IRC:82-2015 (PAV-*) | 2023 revision exists (IRI bands PV-09) | Cite "IRC:82-2015 (2023 rev.)". |
| IRC:73-1980 (XS-*) | 2023 revision published per KB | Cite as "IRC:73-1980 (rev. 2023)"; clause 6.1 for widths. |
| IRC:67-2012 Table 15.1 (SGN-008) | 2022 retained | OK. |
| IRC:99-2018, IRC:35-2015, IRC:93-1985, IRC:119-2015, IRC:SP:55-2014, IRC:SP:41-1994, IRC:SP:12-2015, IRC:86-2018, IRC:38-1988, IS 1944 | current | OK (IRC:SP:55 draft 2nd rev. 2024; IRC:119 under revision). |
| Missing from `STANDARDS` list in `pipeline.py` | IRC:SP:32-2023, IRC:11-2015, IRC:SP:50-2013, IRC:SP:42-2014, Harmonised Guidelines 2021, RPwD Act 2016, Street Vendors Act 2014, MV (Driving) Regulations 2017 | Add once the section-2 rules land so the report's "standards applied" list is complete. |

## Appendix B — Legal hooks for Right-to-Walk findings (for the `s198a_flag` / legal column of the finding register)

| Hook | Use in findings |
|---|---|
| MV (Amendment) Act 2019 s.198A | any non-compliance with a notified IRC standard that can cause death/disability (footpath absent, open drain, trench) |
| MV (Driving) Regulations 2017 reg. 22 | parking on footpath (PRK-003); reg. 16(5) school 25 km/h (TC-005) |
| MV Act s.184 / s.122 | two-wheelers on footpath (PED-013); vehicle left in dangerous position |
| RPwD Act 2016 s.40–46; RPwD Rules 2017 r.15 → Harmonised Guidelines 2021 | kerb ramps, tactile, headroom, gratings, level differences (PED-014..020, 027, DRN-002/003, PAV-008) |
| Street Vendors Act 2014 s.3, Schedules | vending zones (ENC-001, PRK-002) |
| Street-light / electrical: CEA Safety Regulations 2010 **[verify]** | transformers / open junction boxes in walkway (PED-026) |
| Supreme Court Committee on Road Safety directions; SC *Phalodi* 2026 (Art. 21) | framing for "Essential" findings in the executive summary (personas §6.5) |
