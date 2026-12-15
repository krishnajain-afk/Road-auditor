# CFI Road Auditor

**Point a camera at a road or a footpath, get an Indian road safety audit.**

CFI Road Auditor turns a phone, dash-cam, action-camera or smart-glasses video into a Road Safety Audit in the format
Indian authorities already use (IRC:SP:88-2019 Stage 5, existing roads): a numbered findings register with chainage,
the IRC / MoRTH / accessibility clause each finding breaks, risk score and priority, an annotated photo pair per
finding, the responsible agency and the fix, plus PDF, HTML, Excel, CSV, GeoJSON, KML and AutoCAD DXF exports.

It was built for Crashfree India's **Right to Walk** programme, so footpaths get the same rigour as carriageways:
clear width, continuity, kerb ramps, tactile paving, obstructions, parked vehicles, hawkers, open drains, trenches,
bus stops, crossings at side roads and signals, school zones, lighting at night.

| Read this if you are… | Go to |
|---|---|
| New to the project, non-technical | [docs/OVERVIEW.md](docs/OVERVIEW.md) (plain language, 5 minutes) |
| Setting it up on a laptop or a server | [docs/SETUP.md](docs/SETUP.md) |
| An auditor / engineer reading the output | [docs/USER_GUIDE.md](docs/USER_GUIDE.md) |
| Checking which rule says what | [docs/RULES.md](docs/RULES.md) (all 113 rules with clause, agency, checklist item) |
| A developer | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), then the code map below |
| Asking "how accurate is it?" | [docs/EVALUATION.md](docs/EVALUATION.md) |
| Looking for the standards research | [docs/research/](docs/research/) |

> **Status (Dec 2026): v0.3.** End-to-end pipeline, 113 rules, two survey modes (drive / walk), auditor review step, crash-record import, trained pothole
> detector, vision checklist pass, annotated evidence, 32 automated tests, validated on a synthetic ground-truth harness
> and on five real Gurugram footpath walks. It is a **screening and drafting tool for a certified Road Safety Auditor**.
> It does not replace the site visit, the crash-data review and the professional sign-off that IRC:SP:88 requires.

## What it does

1. **Reads the media**: any video or photo ffmpeg can open; GPS from GPX / CSV / NMEA / DJI SRT / QuickTime / GoPro GPMF,
   smoothed and aligned to the frames; without GPS, chainage from an assumed speed (drive 30 km/h, walk 4.5 km/h).
2. **Calibrates the camera**: focal length from EXIF or a device table, pitch from the vanishing point, scale from zebra
   stripes or the measured camera height, then maps the image to a top-down ground plane.
3. **Detects and measures**: lane and edge lines, lane / carriageway width, zebra crossings and their stripe geometry,
   stop lines, humps, painted kerbs, potholes (trained YOLO + classical), signs, signals, poles, vehicles, pedestrians,
   animals, night luminance. The optional **vision checklist pass** (Claude, or an auditor's reviewed JSON) adds the
   semantic items: footpath width and continuity, kerb ramps and slopes, tactile paving, obstructions and their kind,
   bollard spacing, drains, trenches, bus shelters, property accesses, land use, work zones.
4. **Builds a road model**: assets with chainage, side, size and confidence; 50 m segments with metrics and flags.
5. **Applies 113 rules** from 43 Indian references (IRC:35, 67, 103, 86, 73, 99, 93, 38, 82, 119, 11, 80, SP:12, SP:32,
   SP:41, SP:42, SP:50, SP:55, SP:84, SP:88, IS 1944, MoRTH S.O.1522(E), MV Act 2019 s.198A, Harmonised Guidelines for
   Universal Accessibility 2021, RPwD Act 2016, Street Vendors Act 2014, MoRTH black-spot protocol 2015). Every rule is a YAML entry with the clause,
   threshold, severity, users affected, recommendation and agency. Checks that the media cannot support are reported
   **not assessed**, never passed.
6. **Scores and prioritises** with the IRC:SP:88 / Austroads 4x4 matrix (risk 16 / 10 / 5 / 2 → Essential / Highly
   desirable / Desirable / Optional), rolls up the 66-item IRC:SP:88 Stage-5 checklist, and gives an indicative score.
7. **Reports**: PDF and HTML with a chainage strip chart and *original | what the auditor flagged* photo pairs with
   numbered call-outs; Excel register with auditor-response columns; CSV; GeoJSON and KML pins; DXF strip plan; JSON.

## Two survey modes

| | `--mode drive` | `--mode walk` |
|---|---|---|
| Camera | on the dashboard, 1.2-1.5 m, looking along the road | smart glasses or hand-held phone at eye level, on the footpath |
| Surface under the camera | carriageway | footpath |
| Assessed | cross-section, markings, signs, signals, humps, curves, potholes, roadside, lighting, parking, pedestrians, bus stops | footpath width, surface, obstructions, kerb ramps, tactile, drains, trenches, crossings, bus stops, parked vehicles, hawkers, lighting at night |
| Not assessed (reported as such) | footpath detail hidden by parked cars | 20 carriageway-only rules (lane width, lane lines, sign heights, clear zone…) |

## Quick start

```bash
git clone https://github.com/krishnajain-afk/Road-auditor.git && cd Road-auditor
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[ml,api,vlm,dev]"
python -m pytest -q tests                                            # 41 tests

# footpath walk (smart glasses), replaying reviewed vision checklists shipped in the repo
cfi-audit walk.MOV --mode walk --vlm-cache data/reviews/survey1 --road-class urban_arterial \
          --camera-height 1.55 --camera-pitch 12 --out outputs/walk_demo

# drive with a GPX track and the live vision pass (needs ANTHROPIC_API_KEY)
cfi-audit drive.mp4 --track drive.gpx --road-class urban_arterial --posted-speed 50 --camera-height 1.3 --vlm \
          --out outputs/drive_demo

uvicorn cfi_road_auditor.api.app:app --port 8000                     # web upload UI at http://localhost:8000

# the register is a DRAFT until an auditor reviews it: export a template, decide each line in Excel, apply, re-issue
cfi-review template outputs/walk_demo/audit_report.json --out review.csv
cfi-review apply outputs/walk_demo/audit_report.json review.csv --reviewer "A. Sharma" --organisation CFI

# drive survey with GPS and the police crash records of the stretch (MoRTH black-spot test per 500 m)
cfi-audit drive.mp4 --track drive.gpx --crashes crashes.csv --crash-years 3 --road-class state_highway --out outputs/drive_demo
```

Full setup, hosting and recording guidance: [docs/SETUP.md](docs/SETUP.md).

## What it found on real footage

Five smart-glasses walks in Gurugram (Nov 2026, 940 m of footpath, reviewed frame checklists committed under
`data/reviews/`): open trench with an exposed cable and no barricade, open drain gaps, trucks and two-wheelers parked on
the footpath, trees and poles in the clear width, broken and sunken pavers, a signalised junction with no zebra, stop
line or pedestrian signal, side-road junctions without crossings, footpath ends without kerb ramps, bus stops without a
crossing. Numbers and the per-video breakdown are in [docs/EVALUATION.md](docs/EVALUATION.md) section 8.

## Code map

```
cfi_road_auditor/
  cli.py  batch.py  corridor.py  api/app.py      entry points: one audit, many, corridor summary, web/API
  config.py  schemas.py                           settings and the pydantic data model (Asset, Segment, Finding, Report)
  ingest/   media.py gps.py                       frame extraction (ffmpeg), GPS parsing / smoothing / alignment
  geometry/ camera.py road.py                     camera model, pitch & scale calibration, IPM, curvature / gradient
  perception/ yolo.py classical.py fusion.py      detectors and the chainage-level fusion into assets
  vlm/ claude_vision.py                           vision checklist schema v2, prompt, JSON → assets and metrics
  roadmodel.py                                    50 m segments, metrics, confidences, flags
  rules/ engine.py data/irc_rules.yaml            rule engine v2 and the 113-rule base; IRC:SP:88 checklist mapping
  review.py                                       auditor review: accept / modify / reject / add, re-score, regenerate (cfi-review)
  ingest/crashes.py                               crash-record CSV -> per-segment counts and MoRTH black-spot windows
  scoring/risk.py                                 4x4 risk matrix, priorities, score and star bands
  report/ builder.py visuals.py pdf.py tables.py geo.py dxf.py templates/   all exports
  eval/ synth.py synth_video.py harness.py        synthetic ground truth and the accuracy harness
data/models/ cfi_damage.pt cfi_signs.pt           trained detectors (see EVALUATION.md)
data/reviews/<video>/frame_*.json                 reviewed vision checklists for the five Gurugram walks
scripts/ gen_rule_catalogue.py make_review_fixtures.py train_detectors.sh
tests/                                            41 tests (rules, perception, VLM conversion, reports, review, crash records)
```

## Extending it

* **Add a rule**: one YAML block in `cfi_road_auditor/rules/data/irc_rules.yaml` (check types: `asset_conf`, `asset_attr`,
  `asset_size`, `asset_presence`, `asset_requires`, `asset_forbidden_near`, `asset_requires_metric`, `segment_metric`,
  `segment_flag`, `segment_requires_asset`, `density`, `spacing`), then `python scripts/gen_rule_catalogue.py`.
* **Add a detector**: drop weights in `data/models/` and map the class names in `perception/yolo.py`; the capability set
  (what the loaded models can see) gates the rules automatically.
* **Add a vision field**: extend the schema in `vlm/claude_vision.py` and its `vlm_to_detections` / `vlm_to_metrics`.
* **Regression gate**: `python -m cfi_road_auditor.eval.harness --n 60 --known-height` and `pytest` before every release.

## Licence notes

Ultralytics YOLO weights and code are AGPL-3.0 (a commercial licence is needed for a closed networked product);
permissive alternatives are documented in `docs/research/cv_models_and_datasets.md`. The IRC codes are quoted by clause
number only; buy the codes from the Indian Roads Congress.
