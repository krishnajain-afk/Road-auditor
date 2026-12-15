# CFI Road Auditor - user guide (auditors, engineers, authorities, citizens)

## 1. Who uses it and what they get

| User | What they need | Where it is in the output |
|---|---|---|
| Certified Road Safety Auditor (IRC:SP:88) | Draft findings register with chainage, standard clause, risk, evidence, to review and sign | `audit_register.xlsx` (Findings sheet with client-response / action / closure columns), finding sheets in PDF/HTML |
| ULB / PWD executive engineer | What to fix, where, by whom, how urgently; a work order list | PDF sections 3 and 8 (action plan by priority), XLSX, KML for field teams |
| NHAI project director / independent engineer | Compliance with IRC/MoRTH on a concession stretch; defect liability evidence | Compliance matrix, IRC:SP:88 checklist roll-up, GeoJSON for the project GIS |
| Traffic police (DCP Traffic) | Signals, signs, markings, crossings, speed, encroachment | Findings filtered by category (signs, markings, intersection, parking, speed) |
| Urban planner / Smart City SPV | Corridor-level scores, VRU exposure, crossing spacing | Segment summary, star bands by road user, GeoJSON |
| CAD / design consultant | Strip plan to overlay on drawings | `audit_strip_plan.dxf` (metres, local ENU, layers per asset / severity) |
| District Road Safety Committee / court committee | Black-spot style dossier, agency-wise action table | PDF executive summary + action plan; XLSX per agency pivot |
| Citizen / NGO | Simple evidence of a hazard with the rule it breaks | HTML report, evidence JPEGs, KML to share |

## 2. Capturing a survey

1. **Camera**: any phone or action camera. 1080p / 30 fps, landscape. Dash-mount at the windscreen centre so the
   bonnet is out of frame. Measure lens height above the road (tape measure; typically 1.2-1.5 m) and note it.
2. **Position**: run a GPS logger that writes GPX at 1 Hz or better (phone apps: GPS Logger, Open GPX Tracker, Strava
   export; DJI Osmo Action writes a `.SRT` next to the video which is read automatically). Keep the phone clock synced.
3. **Drive**: 20-40 km/h in the kerb-side lane, both directions, once by day and once after dark. Stop at nothing; the
   tool handles stationary periods. For junctions, additionally walk each arm and take photos (audited one by one).
4. **Upload**: web UI (`/`) or CLI. Choose the road class (this selects the IRC thresholds), terrain, posted speed, and
   enter the camera height and tick "height locked" if you measured it.

## 3. Reading the report

* **Safety score / star band** are indicative screening numbers, not an official iRAP rating.
* **Findings register**: ID `CFI-RSA-<km>+<m>-<CAT>-<n>`; severity (critical/high/medium/low) x likelihood -> risk score
  16/10/5/2 -> priority *Essential / Highly Desirable / Desirable / Optional* with indicative time-frames, following
  IRC:SP:88-2019 (Austroads matrix). *Confidence* is the tool's confidence in the observation; tags
  `needs_field_verification` and `low_confidence_detection` must be checked on site before issuing.
* **Compliance matrix** lists every rule with *compliant / non-compliant / not assessed / not applicable*. "Not assessed"
  means the media could not support the check (e.g. footpath width without the vision-language pass) - never a pass.
* **IRC:SP:88 checklist**: the 66 Stage-5 questions rolled up from the rules, with *manual* items the auditor must do
  (crash records, skid resistance, signal phasing, sight triangles).
* **Asset inventory / segments**: everything detected with chainage, side, size and confidence; per-50 m metrics.
* **Evidence**: annotated frames per finding; GeoJSON/KML pins for field verification.

## 4. From draft to issued audit (recommended workflow)

Every report the software writes is stamped **DRAFT - automated screening, not yet reviewed** until a certified auditor
has been through it. The review step is built in:

1. **Open the review screen** (web app: the *Auditor review* button next to the downloads, or `/review/<job id>`), or
   export a template for Excel: `cfi-review template outputs/<run>/audit_report.json --out review.csv`.
2. **Decide every line** with the photo pair open: *accept* (a real deficiency, correctly described), *modify* (real,
   but change the severity, likelihood, wording, recommendation or agency) or *reject* (not a deficiency, duplicate,
   temporary). Write one line of reason for anything rejected or modified. **Add** what the software missed, picking
   a rule from the catalogue so the clause and recommendation fill in, or with your own title.
3. **Submit** (or `cfi-review apply audit_report.json review.csv --reviewer "Name, certificate no." --organisation CFI`).
   The tool re-scores the audit from what you kept, recomputes the compliance matrix and the IRC:SP:88 roll-up, and
   regenerates every output. The reports now carry *Reviewed register (revision n), signed off by ... on ...*, each
   finding carries its review status and your note, rejected findings stay listed in a separate table for the audit
   trail, and the automated draft is kept as `audit_report.draft.json`. A second review creates revision 2.
4. Authority assigns *action_taken* and *closure_date* in the Excel register; re-survey after works and re-run to
   confirm closure. Keep the JSON export as the machine record (every measurement, rule version and camera
   calibration is inside).

## 4b. Crash records (black spots)

IRC:SP:88 asks for the crash history before the site visit. Give the police / iRAD export as a CSV with `--crashes`
(web app: the *Crash records* file box). Columns are matched by name: `lat` and `lon` (placed on the GPS track, within
40 m) or `chainage_m`; `severity` (fatal / grievous / minor / non-injury, or the F / GI / MI / NI codes); optional `date`,
`time` (18:00-06:00 counts as night), `killed`, `injured`, `road_user`. Say how many years the file covers with
`--crash-years` (MoRTH criteria are per 3 years; other spans are scaled). The report then shows crash counts per segment,
tests every 500 m window against the MoRTH black-spot thresholds (5 fatal/grievous crashes or 10 fatalities in 3 years),
flags fatal and pedestrian crash sites against the facilities found there (rules CRS-001 to CRS-004), and checklist
item 2 stops being "manual". Without a crash file these rules are reported as not assessed.

## 5. Limits you must know

* Monocular geometry assumes a flat road: lateral measurements are good to about +/-0.15 m within 20 m when the camera
  height is right; wrong height scales every width proportionally. The tool self-corrects when it sees a zebra crossing.
* Objects outside the camera's field of view do not exist for the tool: a "missing sign" may be on the other side of a
  median or behind a bus. Hence `needs_field_verification`.
* Potholes and cracks need the trained damage detector (`cfi_damage.pt`) for good recall; the built-in classical
  detector is deliberately conservative (few false alarms, misses small potholes).
* Night audits: lighting is judged from image brightness and uniformity, not measured lux; signs' retro-reflectivity is
  not measured.
* Footpath width, obstruction, barrier damage, encroachment, drains and sign legibility require the Claude vision pass
  (`--vlm`, needs an API key) or a segmentation model; otherwise they are reported as not assessed.
* The tool does not replace the certified auditor's judgement, the crash-data review or the authority's design
  responsibility under MV (Amendment) Act 2019 s.198A.

## 6. Footpath walks (Right to Walk surveys)

Record with smart glasses or a phone held at eye level, walking at a normal pace along the footpath, camera tilted
10-15 degrees down so the footpath surface, kerb and the near carriageway edge are all in frame. Run the audit with
`--mode walk --camera-height <eye level, e.g. 1.55>`. The tool then measures the footpath under the camera, reports
footpath defects as footpath defects, and marks carriageway-only rules *not assessed - needs a drive survey*.

What the walk audit reports, and which rule: clear width below 1.8 m (PED-001), obstruction and its kind (PED-012,
PRK-003 for parked vehicles, ENC-001 for hawkers), broken or sunken surface (PED-011), footpath ending without a kerb
ramp (PED-015), kerb ramp too steep or not flush (PED-016/017), missing or broken tactile paving (PED-018/019),
discontinuity (PED-021), open drains and gratings (DRN-001/002/003), trench without barricade (WZ-002) or diversion
(SGN-010), side road without a crossing (INT-006), signal without pedestrian phase / zebra (PED-007/008), bus stop
without crossing (BUS-002), pedestrians forced onto the carriageway (PED-004), night lighting (LGT-005).

Walk the stretch **both sides**, and after dark once, because each walk only sees the footpath under the camera.

## 7. Reading the annotated photos

Each evidence picture is a pair. Left is the original frame. Right is the same frame with every finding in it boxed and
badged with a number; the legend at the bottom gives, for each number, the finding ID, title and severity colour
(red critical, orange high, amber medium, green low). Thin blue boxes are reference assets the auditor used (a zebra,
a signal, a hump), not problems. A badge with no box, placed under the header, is a finding the vision pass reported
for this frame without exact coordinates, or a whole-segment finding; its chainage is in the legend.
