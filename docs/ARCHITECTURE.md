# CFI Road Auditor - architecture and design notes

## 1. Goals
1. Turn ordinary survey media (phone / dash-cam / action-cam / smart-glasses video, photos, optional GPS track) into an
   IRC:SP:88-2019 Stage-5 (existing road) Road Safety Audit that a certified auditor can review, edit and sign.
2. Every finding cites the governing Indian standard clause, states the requirement, the observation (with a measurement
   where possible), a risk rating from the IRC:SP:88 / Austroads matrix, a priority, the responsible agency, the affected
   road users and an evidence frame.
3. Never fake coverage: checklist items that the media cannot support are reported as *not assessed* / *manual*.
4. Degrade gracefully: works with no learned weights (classical CV), gets better with COCO / damage / sign YOLO weights,
   and best with the Claude vision checklist pass.

## 2. Data model (`schemas.py`)
`MediaMeta -> FrameRef[] -> Detection[] -> Asset[]` (de-duplicated, chainage-referenced physical objects and defects),
`Measurement[]` (metric quantities with method and confidence), `Segment[]` (homogeneous 50 m sections with aggregated
metrics / counts / flags), `RoadModel` (the digital twin), `Finding[]` + `ComplianceItem[]` + `ChecklistItem[]` +
`AuditSummary` -> `AuditReport`. Everything is pydantic v2 and serialises to the JSON export unchanged.

Finding ID: `CFI-RSA-<km>+<mmm>-<CAT>-<nn>` (chainage-ordered, category code per the auditor-report spec).

## 3. Ingest (`ingest/`)
* `media.py` - ffprobe metadata (device, rotation, creation time, embedded GPS tags, data/subtitle streams), OpenCV
  frame extraction at fixed time spacing (distance spacing when a track exists), long-edge resize, mean luma -> night flag,
  EXIF for photos (make/model/focal/GPS).
* `gps.py` - GPX / CSV / DJI SRT / NMEA / JSON / QuickTime ISO-6709 / GoPro GPMF (optional dep) -> `GeoPoint[]` with
  `t` relative to media start (absolute GPX times aligned to `creation_time`). `smooth_track()` removes consumer-GNSS
  jitter (centred moving average over 4 s + stationary-point suppression) before chainage integration - without it raw
  1-10 Hz fixes inflate chainage 2-3x and create fake curves. Speed, heading, cumulative chainage, frame interpolation.

## 4. Geometry (`geometry/`)
* `camera.py` - pinhole model; HFOV from EXIF 35 mm focal, device table or default 70 deg; `IPM` (inverse perspective
  mapping) pixel<->ground on the flat-road assumption; bird's-eye warp at 32 px/m; `estimate_vanishing_point()` (Hough +
  weighted intersection voting) -> pitch/yaw self-calibration; `height_above_ground()` (sign / signal mounting height from
  range); `range_from_width()` (sign plate 0.75 m, signal head 0.35 m). Camera height = user value, refined by zebra
  stripe period (IRC:35: 1.0 m) unless `height_locked`.
* `road.py` - IRC design-speed table (IRC:73 / IRC:86), SSD (IRC:66), minimum radii (IRC:38), Kasa circle fit over a
  60 m sliding window with a heading-change significance test (6 deg) and window-edge guard, gradient from altitude,
  heading-change hotspots (junction / sharp-bend candidates), speed profile.

## 5. Perception (`perception/`)
Tiered backends, all returning `Detection` in pixel space; the registry loads what exists in `data/models/`.
* `classical.py` (always on): exposure normalisation (CLAHE) for night; drivable-surface mask (seeded LAB similarity +
  paint union); carriageway width (outer line spacing, fallback mask probes); lane / edge / centre lines in BEV with
  per-row width, dashed/continuous, colour, exclusion of transverse-marking rows; zebra (lateral periodicity ~1.0 m,
  >= 3 regular stripes, stripe width, crossing length); stop line; hump / rumble bands (alternating bars with painted
  black gaps, zebra exclusion); painted kerbs; potholes (local relative darkness on a paint- and kerb-neutral reference,
  texture energy, metric size/aspect, island test, border and edge exclusions, transverse-band exclusion); signs by
  colour + mask-fill + shape (ring vs solid vs triangle, lamp and sky rejection) with range, lateral, mounting height;
  signal lamps in dark housings; poles by dark-column runs crossing the horizon with ground contact; night lighting
  metrics (road luma, uniformity, point sources).
* `yolo.py` - ultralytics adapter with three roles: `general` (COCO -> road users, traffic lights, stop signs, animals),
  `damage` (RDD2022-style D00/D10/D20/D40 or `cfi_damage.pt`), `sign` (`cfi_signs.pt`, Indian sign classes).
* `vlm/claude_vision.py` - Claude vision with a strict JSON checklist schema per key frame (footpath, carriageway,
  markings, signs, signals, calming, roadside, context, hazards, counts). Converted to Detections (source=VLM) and to
  per-frame metrics (`vlm_*`) that the road model promotes to segment metrics.
* `fusion.py` - ground projection (`localise`), class-specific chainage gates, side agreement, confidence = 1 - prod(1-c)
  with multi-frame boost, attribute medians, cross-label sign de-duplication, moving-object counts per frame.

## 6. Road model (`roadmodel.py`)
Measurements -> 50 m segments: lane width (25th percentile, conservative), carriageway width (median), sharpest curve,
steepest grade, night flag, exposure (road users per frame), asset counts, junction flags (signal / stop line / VLM /
GPS heading change).

## 7. Rules (`rules/`)
`irc_rules.yaml` - 62 rules; check types: `asset_conf`, `asset_attr` (with tolerances), `asset_size`, `asset_presence`,
`asset_requires` (upstream/downstream windows, e.g. hump needs sign within 120 m), `asset_requires_metric`,
`asset_forbidden_near`, `segment_metric` (class-keyed thresholds, named thresholds like `min_radius_for_design_speed`),
`segment_flag`, `segment_requires_asset`, `density`, `spacing`. Capability gating: a rule whose asset class no loaded
backend can emit is *not assessed*. `irc_sp88_checklist.yaml` rolls rules up to the 66 Stage-5 questions
(deficient / satisfactory / partially assessed / not assessed / manual).

## 8. Scoring (`scoring/risk.py`)
IRC:SP:88-2019 adopts the Austroads 4x4 likelihood x consequence matrix -> Intolerable (16) / High (10) / Medium (5) /
Low (2) and priorities Essential / Highly Desirable / Desirable / Optional with time-frames. Safety score 0-100 from
risk density per 100 m; indicative 1-5 star band overall and per road-user group (explicitly *not* an iRAP rating).

## 9. Reports (`report/`)
HTML (Jinja), PDF (reportlab), XLSX (findings register with client-response columns, compliance, IRC:SP:88 checklist,
assets, segments, summary), CSV, GeoJSON + KML (track, findings, assets), DXF R2010 strip plan (centreline, edges from
measured widths, chainage ticks, asset symbols, findings with leaders; local ENU metres with lat/lon origin note),
annotated evidence JPEGs.

## 10. API (`api/app.py`)
FastAPI: `POST /api/audits` (multipart) -> background job; `GET /api/audits/{id}`; downloads per format; `GET /api/rules`;
single-page web UI at `/`.

## 11. Known limitations and roadmap
* Flat-road IPM: lateral error grows with pitch error and road crown; longitudinal ~10 %. Use a measured camera height.
* Classical pothole detector is a fallback (F1 ~0.5 on synthetic); the trained `cfi_damage.pt` or RDD2022 weights should
  be used in production, ideally fine-tuned on local footage; cracks need a damage model.
* Footpath width/obstruction, barrier condition, sign legibility, encroachment and drainage need the VLM pass or a
  segmentation model (Mapillary Vistas / IDD classes) - weights are not pip-installable in restricted networks, see the
  CV research note for mirrors and licences.
* Night audits infer lighting from image luminance, not lux; retro-reflectivity needs a retroreflectometer.
* Crash data: CSV import only (`ingest/crashes.py`); no live iRAD / eDAR connection, and black-spot dossiers are a report section, not the MoRTH dossier format.
* Production: GPU inference, 5-10 fps sampling, multi-object tracking, both-direction merge, logins and per-authority
  storage (PostGIS), dashboards. The auditor review step exists (`review.py`, section 13) but runs on a single process
  with no user accounts.

## 12. Additions in v0.3 (Right to Walk release)

### Survey modes
`config.survey_mode` is `drive` or `walk` and flows into the pipeline, fusion, road model and rule engine through
`RoadModel.context["survey_mode"]`. In walk mode: the ground plane under the camera is the footpath (its measured width
becomes `footpath_width_m`); the vanishing-point pitch search is limited to 5-25 degrees down; lane and marking logic
is skipped; geometric mounting heights are dropped for non-vision detections (an eye-level camera cannot measure them);
defects in the central field of view are footpath defects; single-frame potholes are capped at 0.45 confidence;
signal heads are merged per junction; the assumed speed without GPS is 4.5 km/h. Rules that need a carriageway camera
carry `requires_mode: drive` (20 rules) and are reported *not assessed - needs a drive survey*.

### Rule engine v2 (`rules/engine.py`)
* Thresholds may be a number, a `{class: value}` map, a `{group: value}` map (urban / rural / expressway), a
  `{terrain: value}` or `{land_use: value}` map, or a named token.
* Check types added: `asset_requires` with `requires_all`, `requires_metric` (evaluated at the asset's own segment) and
  `asset_where`; `asset_forbidden_near`; `asset_size`; `spacing` with `alt_assets`; segment gates `requires_metric`,
  `requires_metric_any`, `requires_flag_true/false`, `requires_flags`, `requires_count_zero`.
* Capability gating: the set of asset types the loaded detectors and the vision pass can observe is attached to the
  road model; a rule whose required assets are outside it returns *not assessed* instead of a false "compliant".
* `asset_requires` says when its search window reaches beyond the surveyed length (tag `window_beyond_survey`,
  confidence capped at 0.55) instead of asserting that something is absent where the camera never looked.
* Point findings of one rule on the same side within 3 m (`merge_within_m`) merge into one finding spanning the run,
  keeping up to four evidence frames. Segment findings on adjacent segments merge as before.
* Attribute findings are phrased for readers ("surface defect at Ch. 38 m, left, located on the footpath - broken
  pavers"), not as predicate dumps.
* IDs `CFI-RSA-<km>+<mmm>-<CAT>-<nn>` are assigned after all merges.

### Vision checklist schema v2 (`vlm/claude_vision.py`)
Adds footpath accessibility (`continuous`, `both_sides`, `tactile_present/condition`, `headroom_ok`, `kerb_height_m`),
`kerb_ramps[]` with slope and flush state, `footpath_obstructions[]` with a `kind` vocabulary (pole, tree, transformer,
hoarding, parked_car, hawker, construction_material, open_tree_pit, …) and residual clear width, `crossing` (refuge,
bollard spacing, guardrail), `drainage`, `bus_stop`, `property_access`, `work_zone` (trench barricaded, diversion
signed), and `context.land_use / minor_road_junction / cycle_track`. v1 files from earlier reviews still load.
The pass runs live (`--vlm`) or replays reviewed JSON (`--vlm-cache DIR`); `data/reviews/` holds 64 reviewed frames.

### Annotated evidence (`report/visuals.py`)
Every frame that carries findings is rendered with numbered badges in the severity colours, a header with frame time
and chainage, a legend that repeats the finding IDs, thin blue context boxes for reference assets (zebra, signal, hump),
and is paired with the untouched original (*ORIGINAL | WHAT THE AUDITOR FLAGGED*). Findings without image coordinates
are badged under the header and labelled with their chainage. A chainage strip chart (one row per category, marker
size = risk) opens the HTML and PDF.

### Outputs per audit
`audit_report.{pdf,html,json}`, `audit_register.xlsx`, `audit_findings.{csv,geojson,kml}`, `audit_strip_plan.dxf`,
`evidence/<finding>.jpg`, `evidence/frames/frame_*_annotated.jpg` and `_pair.jpg`, `evidence/chainage_strip.png`,
`frames/` (re-usable with `--reuse-frames`). `cfi-batch` audits many files and writes `batch_index.md`;
`python -m cfi_road_auditor.corridor` merges reports into a corridor summary.

## 13. Additions in v0.4 (review, crash records, fonts)

### Auditor review (`review.py`, `api/static/review.html`)
`Finding.review_status` (auto / accepted / modified / added) and `reviewer_note`; `AuditReport.status` (draft / reviewed)
and `AuditReport.review: ReviewMeta` (reviewer, organisation, date, revision, counts, the rejected findings with reasons).
`apply_review(report, review)` is pure: it deep-copies the report, applies the decisions (overrides limited to severity,
likelihood, observed, title, recommendation, agency, chainage, side; risk re-derived from the matrix), drops rejected
findings into `review.rejected`, builds added findings from a catalogue rule or free text (ids continue the
`CFI-RSA-<km>+<mmm>-<CAT>-<nn>` series), rewrites the compliance matrix (a rule whose findings were all rejected becomes
compliant with the reason; a rule with added findings becomes non-compliant), re-runs the IRC:SP:88 roll-up and
`summarise`, and bumps the revision. `review_and_write` keeps `audit_report.draft.json` the first time and regenerates
every output. CLI `cfi-review template | apply` (JSON or the CSV template); API `GET/POST /api/audits/{id}/review` and
the `/review/{id}` page, which shows each finding with its photo pair, three decision buttons, a note, the modify fields
and an "add finding" block, then polls the job until the reports are re-issued. Every output states DRAFT or the sign-off.

### Crash records (`ingest/crashes.py`, rules CRS-001..004)
`load_crashes` reads a CSV with flexible column names (position by lat/lon or chainage, severity words or codes,
killed/injured counts, victim type, date and time). `attach_crashes` places lat/lon records on the GPS track (nearest
point within 40 m, else unplaced), then writes per-segment metrics `crashes_total / fatal / grievous / pedestrian / night`,
`fatalities`, and the MoRTH window metrics `crashes_fg_500m_3yr` and `fatalities_500m_3yr` (500 m centred on the segment,
scaled from the file's period to 3 years), plus `context.crash_data` for the report. The CRS rules are ordinary
`segment_metric` / `segment_requires_asset` checks, so they are "not assessed" when no file is given; checklist item 2
maps to them. Observations for record-based metrics are phrased from `_METRIC_PHRASES`, not as variable names.

### PDF fonts (`report/pdf.py`)
DejaVu Sans (shipped with matplotlib, or the system copy, or `CFI_PDF_FONT_DIR`) replaces Helvetica so that >=, the
rupee sign, degree and diacritics print; Devanagari needs complex-text shaping that reportlab lacks, so Hindi text is
for the HTML report (print it to PDF from a browser).

