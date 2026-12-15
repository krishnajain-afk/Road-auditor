# CFI Road Auditor - QA report (break-it pass)

Date: 2026-12-15 | Tested revision: `516e21c` (working tree also carried uncommitted edits to
`report/builder.py`, `report/pdf.py`, `report/templates/report.html`, `schemas.py`, new `report/visuals.py`
that landed *during* this session; the step-2 drive run and all edge runs used the tree as of 05:44 UTC, the
regression re-run at the end used the tree as of 05:58 UTC).
Environment: Python 3.13 venv, 4 vCPU CPU-only, ffmpeg 6.1.1, weights present in `data/models/`
(yolo11s, cfi_damage, cfi_signs), Playwright/Chromium via node 22, pdftoppm.

Scratch artefacts (fixtures, logs, screenshots, every output set) are under
`/tmp/claude-0/s/243179377837/scratchpad/qa/` - `drive/`, `edge_out/<case>/`, `api_jobs/`, `*.png`, `*.log`,
`check_outputs.py` (the validator used below), `run_edges.sh`, `shot.js`.

Defect counts: **High 4 | Medium 7 | Low 11** (QA-01 .. QA-22).

---

## Step 1 - Test suite and evaluation harness

| Command | Result | Pass |
|---|---|---|
| `python -m pytest -q tests` | 12 passed (note: `addopts = "-q"` + `-q` = `-qq`, so the summary line is suppressed; run without `-q` to see counts) | PASS |
| `python -m cfi_road_auditor.eval.harness --n 20 --out .../qa/eval --known-height` | exit 0, 3.8 s, `metrics.json` written | PASS |

Harness metrics (`qa/eval/metrics.json`, n_scenes=20, known height):

| class | tp | fp | fn | P | R | F1 |
|---|---|---|---|---|---|---|
| zebra_crossing | 7 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| stop_line | 3 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| speed_hump | 1 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| pothole | 19 | 1 | 13 | 0.95 | **0.59** | 0.73 |
| sign | 19 | 1 | 3 | 0.95 | 0.86 | 0.91 |
| traffic_signal | 6 | 0 | 2 | 1.00 | 0.75 | 0.86 |
| lane_line | 75 | 3 | 7 | 0.96 | 0.92 | 0.94 |
| pole | 14 | 2 | 4 | 0.88 | 0.78 | 0.82 |

Measurements: pitch MAE 0.08 deg (95 % within 0.5), lane width MAE 0.055 m (95 % within 0.15),
carriageway width MAE 0.54 m (**only 68 % within 0.3 m**, rel. err 4.2 %), line width MAE 0.061 m
(**54 % within 0.06 m tol**), pothole width MAE 0.07 m, mounting height MAE 0.064 m, sign forward range MAE
0.87 m (p90 1.6 m), stripe width MAE 0.016 m, crossing length MAE 0.36 m; 1 scene with carriageway/lane width
missing.

## Step 2 - Synthetic drive fixture, end-to-end

| Command | Result | Pass |
|---|---|---|
| `python -m cfi_road_auditor.eval.synth_video .../qa/sv` | 41 s; 12.6 MB mp4 (1280x720, 10 fps, 72.1 s, creation_time 2026-11-07T06:30:00Z), gpx 721 pts @10 Hz, gt json | PASS |
| `python -m cfi_road_auditor.cli sv/synthetic_drive.mp4 --track sv/synthetic_drive.gpx --out qa/drive --camera-height 1.35` | 25 s, exit 0; 13 findings (3 critical / 8 high / 2 medium), score 25.0, 1 star, coverage 49.2 %, length 586.0 m, 72 frames, 12 segments, 28 assets | PASS (runs) |

Output file validation (`check_outputs.py qa/drive`):

| File | Check | Result |
|---|---|---|
| audit_report.json | parses, no NaN/Infinity, summary.n_findings == len(findings) | PASS |
| audit_report.html | renders in Chromium 1300 px, 0 console/network failures, 11/11 `evidence/*.jpg` resolve in place, no NaN tokens | PASS (see QA-04/QA-12 for moved-file and phone) |
| audit_report.pdf | `%PDF` header, 882 905 B, 14 pages (pdfinfo) | PASS |
| audit_register.xlsx | opens; sheets Findings/Compliance/Assets/Segments/IRC_SP88_Checklist/Summary; Findings 13 = JSON 13, Compliance 66 = 66, Checklist 66 = 66, Assets 28 = 28, Segments 12 = 12, Summary.n_findings 13 | PASS |
| audit_findings.csv | 13 data rows = JSON = XLSX | PASS |
| audit_findings.geojson | 40 features, every feature has coordinates in range; 11 finding points = 11 findings with geo (2 corridor-level findings have no geo - expected) | PASS |
| audit_findings.kml | parses as XML (minidom) | PASS |
| audit_strip_plan.dxf | `ezdxf.recover.readfile` 0 errors, 140 entities, 21 layers | PASS |

Findings-count consistency JSON 13 / CSV 13 / XLSX 13 / HTML register 13 / PDF register 13: PASS.

Content defects found in this run: QA-03 (zebra stripe reported as CRITICAL pothole), QA-05 (2 findings with
no evidence), QA-09 (systematic -7.3 m chainage bias, 586 m vs 600 m), QA-14, QA-15. Detection vs ground truth:
all 4 signs, 2 zebras, stop line, signal, 6/6 poles and 4/4 potholes found (plus 2 false potholes on zebra
stripes, 1 false `sign_mandatory` @347 m, 1 duplicate pole @118 m); the unmarked hump @520 m was missed.

## Step 3 - Edge inputs (`run_edges.sh`, one output dir each under `qa/edge_out/`)

Sanity columns: NaN / negative lengths / chainage > length+40 / coverage 0-100 / empty title were checked by
`check_outputs.py` on every run - none of those failed anywhere. "Runs" = exit 0 and all 8 formats written.

| # | Case | Command (abridged) | Runs | Report sane? | What is wrong |
|---|---|---|---|---|---|
| a | JPEG, no EXIF | `cli photo_noexif.jpg` | yes, 3 s | 2 medium findings (lane 3.33 m < 3.5, carriageway 6.66 m < 7.0), score 25.5, 1 star, length 0 | QA-10 (photo scored 1 star), QA-11 (false width findings from uncalibrated height) |
| b | portrait 720x1280 3 s 30 fps | `cli portrait.mp4` | yes | length 16.7 m, pitch self-calibrated to 9.4 deg, RSH-001 "lateral offset = 0.0" (pole at 0 m offset), carriageway 3.65 m | geometry garbage on anamorphic input is expected; no crash. QA-11 |
| c | 0.5 s video | `cli short.mp4` | yes | 1 frame, length 0, 2 medium findings, score 25.5, 1 star | QA-10, QA-11 |
| d | rotation metadata (display-matrix rotation=90) | `cli rotated2.mp4` | yes | media reported 720x1280 (w/h swapped), ffmpeg auto-rotates frames, 0 assets, 0 findings, score 100 | consistent; see QA-21 (`_apply_rotation` stub on OpenCV fallback). Note `-metadata:s:v rotate=90` with ffmpeg 6.1 writes no tag at all, so that variant is a plain landscape clip |
| e | PNG | `cli photo.png` | yes | identical to (a) | QA-10, QA-11 |
| f | GPX with 1 point | `cli sv.mp4 --track one_point.gpx --max-frames 15` | yes | falls back to assumed speed (positioning text correct), 5 findings | **QA-06**: GeoJSON `LineString` with a single position + 1-coordinate KML LineString (invalid); PED-005 finding without evidence (QA-05) |
| g | GPX times all 1 h before media creation time | `cli sv.mp4 --track before.gpx --max-frames 30` | yes | **not sane**: all 30 frames clamped to the last fix -> segments S001..S011 have 0 frames, S012 has 30; 3 asset findings at "Ch. 600 m" (CRITICAL pothole, hump), 4 segment/corridor findings with no evidence; positioning text claims a valid GPS track | **QA-02** |
| h | CSV lat/lon only | `cli sv.mp4 --track latlon.csv --max-frames 30` | yes | track spread uniformly over duration, 73 fixes, length 573.8 m, 11 findings | OK; QA-05 (2 findings without evidence) |
| i | DJI-style `.SRT` sidecar (same stem) | `cli dji_clip.mp4` | yes | SRT auto-detected (97 fixes), length 70.3 m for a 10 s / ~83 m clip | QA-09 (-15 % length on a short clip = 2 x 4 m edge loss), QA-11 (lane 3.34 / carriageway 6.68 false findings) |
| j | `--mode walk` on the drive synthetic | `cli sv.mp4 --track gpx --mode walk --max-frames 30` | yes | 3 findings: PED-005 "no zebra crossing between Ch 0 and 577 m", PED-008 "signal without zebra", INT-001; 0 zebra assets (drive mode finds 2 on the same frames) | **QA-07** |
| k1 | `--vlm-cache` empty dir | `cli dji_clip.mp4 --vlm-cache vlm_empty` | yes | "VLM cache: 0 frame checklists loaded", identical to (i) | OK |
| k2 | `--vlm-cache` dir with malformed JSON | `cli dji_clip.mp4 --vlm-cache vlm_bad` | **NO - exit 1** | traceback `AttributeError: 'str' object has no attribute 'get'` in `vlm/claude_vision.py:91 vlm_to_detections`; no outputs at all | **QA-01** (unparseable `{not json` is skipped correctly; a parseable file with wrong types kills the run) |
| l | `--interval 0.2 --max-frames 20` | `cli sv.mp4 --track gpx --interval 0.2 --max-frames 20` | yes | interval thinned to 72.1/20 = 3.6 s, 20 frames, 11 findings; methodology still prints "20 frames at 0.2s" | LOW: sampling text wrong after thinning (QA-19); QA-05 |
| m | 641x361, no audio | `cli odd.mp4` | yes | 3 frames, 2 medium width findings | QA-11 |
| n | all-black video | `cli black.mp4` | yes | is_night flagged, LGT-001 "road_luma 15 < 45" high, length 25 m, no crash | OK |
| extra | `--interval 0` | `cli short.mp4 --interval 0` | **NO** | `ZeroDivisionError` in `ingest/media.py:197 extract_frames` after ffmpeg `fps=1/0.0` fails | QA-08 |
| extra | `--segment 0` on photo | `cli photo.jpg --segment 0` | yes | one segment 0-0 m | QA-08 |

## Step 4 - API (`uvicorn cfi_road_auditor.api.app:app --port 8799`, `CFI_JOBS_DIR=qa/api_jobs`)

| Request | Result | Pass |
|---|---|---|
| `POST /api/audits` multipart image + `--form-string road_class/title/location` | 200 `{job_id, queued}`; job done in 6 s; summary populated | PASS |
| poll `GET /api/audits/{id}` | queued -> running -> done; job.json persisted | PASS |
| `GET /download/{pdf,html,xlsx,csv,dxf,json}` | 200, correct MIME + `Content-Disposition: attachment; filename="{id}_..."` | PASS |
| `GET /download/{geojson,kml}` for a photo job | 404 "not available" (no geo -> files not written) | PASS (document it) |
| `GET /download/exe` | 400 with allowed list | PASS |
| `GET /api/audits/{id}/evidence/<name>` | 200 image/jpeg | PASS |
| `GET /api/audits/../../etc/passwd`, `..%2F..%2Fetc%2Fpasswd`, `%2e%2e%2f...` | 404 (route does not match) | PASS |
| `GET /api/audits/{id}/evidence/../../pyproject.toml`, `..%2F..%2Fpyproject.toml`, deep `..%2F` to /etc/passwd (`curl --path-as-is`) | 404 (resolve() + prefix check holds) | PASS |
| bad `road_class=cow_path` / `terrain=lunar` | 400 `"'lunar' is not a valid Terrain"` | PASS |
| missing `media` field | 422 | PASS |
| **0-byte upload** (`empty.mp4`, `empty.jpg`) | 200 queued, then `failed` with raw `CalledProcessError` text incl. server path / "Cannot read image" | FAIL - QA-08, QA-17 |
| `media=notes.txt` | 200 queued -> failed (ffprobe) | FAIL - QA-08 |
| filename `../../x.jpg` | saved as `input.jpg` (suffix only) | PASS |
| `camera_height=-5` (image) / `camera_height=0` (video) | 200, job **done**: height -5.00 m in methodology; height 0 -> "pothole size 0.00 x 0.00 m" and "mounting height 0.66 m" findings | FAIL - QA-08 |
| `interval=0`, `max_frames=0`, `segment=0` (video) | 200 queued -> `failed: float division by zero` | FAIL - QA-08 |
| `survey_mode=fly` | silently treated as drive | FAIL (low) - QA-08 |
| two concurrent uploads | both done, separate job dirs | PASS (no concurrency cap - QA-22) |
| HTML downloaded from `/download/html` | `<img src="evidence/...jpg">` -> `/api/audits/{id}/download/evidence/...` = **404**: every evidence photo broken in the web UI's HTML | FAIL - **QA-04** |
| server log | 0 tracebacks; `kill <pid>` left a defunct worker, `pkill -f` needed | - |

Server was stopped at the end (`pkill -f "uvicorn cfi_road_auditor.api.app:app --port 8799"`, health check refused afterwards).

## Step 5 - Report quality (HTML in Playwright, PDF via pdftoppm)

Screenshots: `qa/drive_html_1300.png`, `qa/drive_html_1300_full.png`, `qa/drive_html_390.png`,
`qa/drive_html_390_full.png`, `qa/crop390_*.png`, `qa/crop1300_*.png`, `qa/pdf_page-0{1,2,3}.png`, `qa/pdf_page4-04.png`.

| Check | 1300 px | 390 px (phone) |
|---|---|---|
| document scroll width | 1300 (no overflow) | **812 px** -> horizontal scroll, 6 of 21 tables wider than viewport |
| `<meta name=viewport>` | absent | absent (phone browsers render at ~980 px and zoom out) |
| broken images (HTML in its folder) | 0 / 11 | 0 / 11 |
| broken images (HTML copied alone to another folder) | **11 / 11** | 11 / 11 |
| NaN / None / undefined tokens in body text | 0 | 0 |
| smallest table font | 12 px | 12 px (~5 px effective after phone zoom-out) |
| tables readable | yes | register table columns 60-120 px wide, text wraps word-by-word ("CFI-RSA-00+297-PAV-04" on 3 lines) |

PDF pages 1-4: layout sound (A4, grid tables, images proportional). Issues: header cell "Risk" wraps to
"Ris / k" and severity "medium" to "mediu / m" because the Risk (9 mm) and Sev. (13 mm) columns are too narrow
for 7.5 pt (QA-13); executive-summary star band is rendered as a single `*` (ASCII) - fine but inconsistent
with HTML's ★; page 2 register uses 7.5 pt for 13 rows - still legible at 100 %.

## Step 6 - Rule-engine sanity on `qa/drive/audit_report.json`

| Check (all 13 findings) | Violations |
|---|---|
| `standard_ref` non-empty | 0 |
| `recommendation` non-empty | 0 |
| priority consistent with risk_score (16->P1, 10->P2, 5->P3, 2->P4) | 0 (also 0 across all 16 edge/API runs) |
| chainage within [0, length+40] | 0 |
| chainage_end >= chainage | 0 |
| evidence frame file exists | **2 violations**: `CFI-RSA-00+000-PAV-06` (PAV-002 density) and `CFI-RSA-00+112-PED-01` (PED-005 spacing) have `evidence: []` -> QA-05 |
| finding_id chainage matches chainage_m | 0 |
| duplicate finding ids | 0 |
| compliance rows with "engine error" | 0 |
| rules evaluated | 66 (docs say 62 - QA-16) |

Semantic violations (not caught by the structural checks): CRITICAL/P1 finding on a 0.39-confidence,
single-frame detection that is a zebra stripe (QA-03); PED-005 text "300 m gap > 300 m" (QA-15);
IDs not chainage-ordered (QA-14).

---

## Defects

Format: `QA-nn: title | severity | repro | observed | expected | suggested fix (file:function)`.

**QA-01: Malformed VLM cache JSON aborts the whole audit** | **High** |
`cli dji_clip.mp4 --vlm-cache qa/edge/vlm_bad` (dir contains `frame_000001.json` = `{"footpath": {...}, "counts": null, "signs": "none"}`) |
`AttributeError: 'str' object has no attribute 'get'` at `vlm/claude_vision.py:91` (`for s in j.get("signs")...: s.get(...)`), exit 1, no outputs |
A bad reviewed/cached checklist should be skipped with a warning (as the unparseable file already is) and the audit should complete |
`pipeline.py:audit` - wrap `vlm_to_detections` / `vlm_to_metrics` per frame in `try/except Exception as e: log.warning(...); continue`; `vlm/claude_vision.py:vlm_to_detections` - guard every container (`if isinstance(s, dict)`, `sg = j.get("signals") if isinstance(j.get("signals"), dict) else {}`), ideally validate against a pydantic `ChecklistJSON` model.

**QA-02: GPS track whose clock does not overlap the media is silently clamped - wrong chainages, false findings** | **High** |
`cli sv.mp4 --track qa/edge/before.gpx --max-frames 30` (GPX identical to the good one, timestamps 1 h earlier) |
`_to_track` gives every fix a negative `t` (-3600..-3528 s); `interpolate_at` clamps all 30 frames to the last fix -> all frames at Ch. 590-600, segments S001-S011 empty, CRITICAL pothole / hump / pothole findings "at Ch. 600 m", 4 findings without evidence, methodology says "GPS track with 716 fixes" with no warning |
Detect that frame times [0, duration] do not intersect track times; warn, add a limitation, and either (a) re-align (first fix -> t=0 when the offset is a whole number of hours/minutes = timezone/clock error) or (b) fall back to the uniform-spread branch used for untimed tracks; never clamp more than a few seconds |
`ingest/gps.py:_to_track` (after computing `t`, compare `[min t, max t]` to `[0, media.duration_s]`; if overlap < 50 % log + shift/spread, store `track_alignment` in `media.extra`), `ingest/gps.py:sync_track_to_frames` (refuse to clamp frames more than ~5 s outside the track; leave `chainage_m=None` and let `estimate_chainage_without_gps` take over), `pipeline.py:audit` (surface the alignment in `methodology.positioning` and `limitations`).

**QA-03: Zebra stripe reported as CRITICAL pothole (false P1 finding)** | **High** |
`cli sv.mp4 --track gpx --out qa/drive --camera-height 1.35`; finding `CFI-RSA-00+112-PAV-02`, evidence `qa/drive/evidence/CFI-RSA-00+112-PAV-02.jpg` |
Damage detector fires on the right-most zebra stripe at 0.39 confidence, single frame, fused size "0.88 x 4.11 m"; `severity_by_size` (width >= 0.45 m -> critical) escalates it to CRITICAL / risk 16 / P1 and it is the #3 "top risk" in the executive summary. A second stripe hit (conf 0.26 @413 m) sits in the asset inventory as a pothole. Ground truth has no pothole within 50 m |
Low-confidence single-frame detections must never become P1; potholes overlapping transverse markings must be suppressed; implausible footprints (4.1 m long) must not drive severity |
`perception/fusion.py:fuse` - after clustering, drop POTHOLE/CRACK assets whose chainage lies within a ZEBRA_CROSSING / STOP_LINE / SPEED_HUMP asset's [chainage, chainage_end] (+/- 2 m) unless conf >= 0.7 and n_obs >= 2; clamp pothole `size_m` length to <= 2 x width before use; `rules/engine.py:_severity` - apply `severity_by_size` escalation only when `asset.confidence >= 0.5 and asset.n_observations >= 2`, otherwise cap at the rule's base severity and add tag `low_confidence_detection`; `rules/data/irc_rules.yaml` PAV-001 `min_conf: 0.3` -> 0.45.

**QA-04: HTML served by the API / shared alone has every evidence image broken** | **High** |
`GET /api/audits/{id}/download/html`, open in browser; or `cp qa/drive/audit_report.html elsewhere/` and open |
`<img src="evidence/CFI-...jpg">` resolves to `/api/audits/{id}/download/evidence/...` = 404; moved file: 11/11 images broken (Playwright `naturalWidth == 0`) |
Evidence must render from the web UI and when the HTML is e-mailed on its own |
`report/builder.py:write_html` - add `embed_images: bool` that inlines JPEGs as `data:image/jpeg;base64,` (evidence JPEGs are ~60 kB each; the 13-finding report would grow to ~0.9 MB) or write a `audit_report_standalone.html`; `api/app.py:download` - for `kind == "html"` either serve the embedded variant or rewrite `src="evidence/` -> `src="/api/audits/{job_id}/evidence/` before returning (use `HTMLResponse`). Mention in README that `audit_report.html` needs its `evidence/` folder.

**QA-05: Corridor- and segment-level findings have no evidence frame** | **Medium** |
drive run: `CFI-RSA-00+000-PAV-06` (density), `CFI-RSA-00+112-PED-01` (spacing); also f, g, h, j, l runs; g: XS-003 / SGN-006 / INT-004 when the segment has no frames |
`evidence: []`, no annotated JPEG, PDF/HTML finding sheet has no picture, CSV `evidence_frame` empty |
Every finding carries at least a representative frame (IRC:SP:88 register needs a photo per item) |
`rules/engine.py:_mk_finding` - when neither `asset.best_frame_path` nor `seg.frame_indices` is available, pick `min(rm.frames, key=lambda f: abs((f.chainage_m or 0) - chainage))` (for spacing/density use the midpoint of `[chainage, end]`) and add `Evidence(note="nearest frame to Ch. x m")`; `_chk_density` / `_chk_spacing` pass `seg=self._segment_at(rm, mid)`.

**QA-06: Single-fix track produces invalid GeoJSON/KML (LineString with one position)** | **Medium** |
`cli sv.mp4 --track qa/edge/one_point.gpx --max-frames 15`; also any iPhone video with only the QuickTime ISO-6709 fix (`track_from_video` returns 1 point) |
`audit_findings.geojson`: `{"type":"LineString","coordinates":[[73.8566937,18.5204228]]}` (RFC 7946 3.1.4 requires >= 2 positions; QGIS/ogr reject or warn); KML `<LineString><coordinates>` with one tuple; findings carry no geo although a location is known |
Write a `Point` "survey_location" feature and geo-tag findings with it (approximate), or omit the track |
`report/geo.py:write_geojson` / `write_kml` - `if len(rm.track) >= 2: LineString ... elif len(rm.track) == 1: Point`; `pipeline.py:audit` - when `len(track) == 1` set `fr.geo = track[0]` for all frames (flagged `approximate_location` in limitations) so findings/assets get a position.

**QA-07: Walk mode raises false "no zebra crossing" findings** | **Medium** |
`cli sv.mp4 --track gpx --mode walk --max-frames 30` |
PED-005 "no zebra crossing between Ch. 0 m and Ch. 577 m" (high), PED-008 "traffic signal without zebra crossing" (high), INT-001 "signal without stop line"; 0 zebra/stop-line assets although the same frames yield 2 zebras + 1 stop line in drive mode. `detectable_assets()` still advertises `zebra_crossing`, `stop_line`, `lane_line` in walk mode so the rules are not gated |
Rules that need carriageway-plane markings must be *not assessed* in walk mode |
`pipeline.py:detectable_assets` - take `survey_mode`; in `walk` remove `{zebra_crossing, stop_line, lane_line, centre_line, speed_hump, rumble_strip}` from caps; and/or `rules/data/irc_rules.yaml` add `requires_mode: drive` to PED-005, PED-008, INT-001, MRK-003, MRK-004 (consistent with the XS-/MRK-005..7 gating already present).

**QA-08: No input validation in API and CLI - doomed or nonsensical jobs are accepted** | **Medium** |
API: `curl -F media=@empty.mp4`, `-F media=@notes.txt`, `--form-string camera_height=-5`, `camera_height=0`, `interval=0`, `max_frames=0`, `segment=0`, `survey_mode=fly`; CLI: `--interval 0`, `--segment 0`, `--camera-height -5` |
All return 200 `queued`; later `failed: float division by zero` (interval/max_frames/segment 0, `media.py:197` and `_extract_frames_ffmpeg`), `failed: Command '['ffprobe', ... '/tmp/.../input.mp4']' returned non-zero exit status 1` (raw CalledProcessError), or **done** with garbage: height 0 -> "pothole size 0.00 x 0.00 m" + "mounting height 0.66 m" findings; height -5 accepted; `survey_mode=fly` silently = drive. CLI `--interval 0` tracebacks with `ZeroDivisionError` |
400/422 at upload time with a message; CLI argparse rejects; pipeline guards |
`api/app.py:create_audit` - check `Path(media.filename).suffix.lower() in IMAGE_EXT | VIDEO_EXT`, reject when the saved file is 0 B (`mp.stat().st_size == 0`), `interval > 0`, `max_frames >= 1`, `segment >= 10`, `0.3 <= camera_height <= 5`, `-10 <= camera_pitch <= 45`, `30 <= hfov <= 150`, `survey_mode in ("drive","walk")` -> `HTTPException(400)`; `cli.py:main` - argparse `type=` validators (`positive_float`, `choices` already exist for mode); `config.py` - pydantic `Field(gt=0)` on `frame_interval_s`, `segment_length_m`, `height_m`, `Field(ge=1)` on `max_frames` so both entry points share the contract; `ingest/media.py:extract_frames` - `interval_s = max(interval_s, 1e-3)`.

**QA-09: Track smoothing shrinks the corridor and shifts every chainage ~-7 m** | **Medium** |
drive run vs `sv/synthetic_drive.json`; unit check: smooth a straight 30 km/h, 10 Hz, 72 s track with `smooth_track()` |
Straight-line test: raw 599.3 m -> smoothed 591.0 m; first smoothed point 4.0 m *ahead* of the real start, last 4.4 m before the end (edge padding of the 4 s box filter biases the ends by ~`v*window/4`). Drive run: 19 matched assets have median -7.9 m (mean -7.3 m) chainage error vs ground truth (poles 50/150/250/... -> 41.9/141.7/241.7/...), length 586 vs 600 m; 10 s SRT clip 70.3 vs ~83 m (-15 %). Residual ~3 m beyond the smoothing bias is unexplained (frame time stamping `t = i*interval` after `fps=1/N` should be checked with `showinfo`) |
Chainage 0 at the first fix and length within 1 % on synthetic data; chainage bias < 2 m |
`ingest/gps.py:smooth_track` - replace `np.pad(mode="edge")` + full-width convolution with a symmetric shrinking window at the ends (`for i < pad: mean(x[0:2i+1])`, mirrored at the tail) or `scipy.ndimage.uniform_filter1d(..., mode="reflect")` on the *residual* after removing the linear trend; add a unit test asserting |cumulative length - raw length| < 1 % and |first smoothed - first raw| < 1 m on a straight synthetic track; `ingest/media.py:_extract_frames_ffmpeg` - use `-vf "fps=1/N:round=near"` and stamp `t` from `showinfo` pts or `(i + 0.5) * interval` if ffmpeg picks mid-interval frames.

**QA-10: A single photo / sub-second clip gets 1 star and score 25 from two MEDIUM findings** | **Medium** |
`cli photo_noexif.jpg`, `cli short.mp4`, API photo job |
`summarise()` normalises total risk (5 + 2 = 7) by `max(length, 30 m)` -> 23 risk per 100 m -> score 25.5, star 1 (same band as the 600 m drive with 3 CRITICALs); every photo audit will read as a 1-2 star road, which is not defensible to an authority |
For `length < 100 m` or `n_frames <= 1` the star band / score should be "n/a - spot check" (or normalised per finding, not per metre) and the HTML/PDF should say so |
`scoring/risk.py:summarise` - `if len(rm.frames) <= 1 or rm.length_m < 100: star_rating = 0` (schema allows int; render "n/a") and compute `overall_score` from severity counts only; `report/templates/report.html`, `report/pdf.py` - render "not rated (spot photo)" when `star_rating == 0`.

**QA-11: Uncalibrated camera height yields systematic false lane / carriageway width findings** | **Medium** |
every run without a zebra in view: a, c, e, i, m (and the API photo job) |
Default `height_m = 1.3` vs true 1.35 scales all IPM widths by 0.963: lane 3.33-3.34 m (truth 3.5), carriageway 6.62-6.68 m (truth 7.0) -> XS-001 (medium, risk 5) and XS-002 (medium, risk 2) non-compliance in every short clip/photo; the 0.15 / 0.25 m tolerances do not cover the stated +/-0.15 m IPM error plus a 4 % scale error. In the drive run (zebra-calibrated to 1.36 m) the same road passes |
Width rules need a tolerance that grows with camera uncertainty, and findings from an uncalibrated camera must be tagged `needs_field_verification` with reduced confidence |
`rules/engine.py:_chk_segment_metric` - effective tolerance = `max(chk.tolerance, k * thr)` with `k = 0.05` when `rm.camera.source` contains neither `exif` nor `zebra_scale` nor `height_locked` (expose `cam.confidence`); add `extra_tags=["needs_field_verification"]` and `conf=0.4` in that case; `pipeline.py:_limitations` - add "camera height not calibrated (default 1.30 m): widths carry ~+/-5 % scale uncertainty" when applicable.

**QA-12: HTML report is not phone-friendly** | **Low** |
`node qa/shot.js qa/drive/audit_report.html` at 390 px (`qa/drive_html_390_full.png`, `qa/crop390_0.png`) |
No `<meta name="viewport">`; page scrolls horizontally to 812 px; 6/21 tables wider than the viewport; register cells wrap IDs over 3 lines |
Readable on a phone (auditors open the link from WhatsApp/e-mail in the field) |
`report/templates/report.html` - add `<meta name="viewport" content="width=device-width,initial-scale=1">`; wrap each `<table>` in `<div class="tw" style="overflow-x:auto">`; `@media (max-width:600px){ body{padding:16px} table{font-size:11.5px} }`; consider stacking the finding-sheet key/value tables.

**QA-13: PDF columns too narrow - words split mid-word** | **Low** |
`pdftoppm -f 2 -l 2 qa/drive/audit_report.pdf` (`qa/pdf_page-02.png`) |
Register header "Risk" renders "Ris / k", severity "medium" renders "mediu / m" (Risk 9 mm, Sev. 13 mm at 7.5 pt) |
No intra-word breaks |
`report/pdf.py:write_pdf` - `colWidths=[27, 14, 58, 38, 16, 11, 21] * mm` for the register (take 4 mm from Finding and 2 mm from Standard), or abbreviate header to "R" / use `wordWrap="LTR"` only on text columns.

**QA-14: Finding IDs are not chainage-ordered as documented** | **Low** |
drive run: `CFI-RSA-00+000-PAV-06` (Ch. 0) vs `CFI-RSA-00+052-PAV-01` (Ch. 53) |
Per-category counter increments in rule-evaluation order (`_mk_finding`), then `evaluate()` sorts by risk; ARCHITECTURE.md 2 says "chainage-ordered" |
Within a category, `-01` is the lowest chainage |
`rules/engine.py:evaluate` - after collecting findings, re-number: sort by `(category, chainage_m)` and rewrite `finding_id` (keep a `seq` field for traceability), before the final risk sort.

**QA-15: PED-005 wording inconsistent and rounds to a self-contradicting message** | **Low** |
drive run finding `CFI-RSA-00+112-PED-01` |
Title/requirement say 250 m, `check.max_gap_m` is 300; observed text "300 m gap > 300 m" (actual 300.49 m) |
Title, requirement and threshold agree; message shows one decimal |
`rules/data/irc_rules.yaml` PED-005 - either `max_gap_m: 250` or retitle "exceeds 300 m (IRC:103 250 m + 20 % tolerance)"; `rules/engine.py:_chk_spacing` - format `f"{b - a:.1f} m gap > {max_gap} m"`.

**QA-16: Documentation says 62 rules, the engine evaluates 66** | **Low** |
`grep -c "^- id:" cfi_road_auditor/rules/data/irc_rules.yaml` = 66; `methodology.rules_evaluated = 66`; README.md and docs/ARCHITECTURE.md 7 say 62 |
Keep a single source of truth |
README.md / docs/ARCHITECTURE.md - update, or generate the number in the docs from the YAML (`scripts/`).

**QA-17: Absolute server paths leak into every export and into API error strings** | **Low** |
`qa/drive/audit_findings.csv` column `evidence_frame`, XLSX Findings/Assets, `audit_report.json` (`outputs`, `media.path`, `evidence[].frame_path/crop_path`: 61 occurrences of the scratch path), `api_jobs/<id>/job.json` `error` (full ffprobe command line) |
Exports contain machine-specific paths (`/tmp/.../qa/drive/evidence/...`) so the CSV/XLSX register cannot be opened on another PC, and the public `GET /api/audits/{id}` / `/download/json` expose the server's filesystem layout |
Relative paths (`evidence/<id>.jpg`, `frames/frame_000012.jpg`) in CSV/XLSX/JSON; sanitised error messages via the API |
`report/tables.py:_row` and `write_xlsx` (Assets) - `os.path.relpath(p, out_dir)`; `report/builder.py:write_all_outputs` - relativise `frame_path`/`crop_path`/`outputs`/`media.path` in the JSON dump (keep absolute in memory); `api/app.py:_run_job` - `error=type(e).__name__ + ": " + str(e).split("/")[0]` or a mapped user message ("media could not be decoded").

**QA-18: `audit_report.json` drops frames, so JSON consumers cannot recover frame count / per-frame chainage** | **Low** |
`qa/drive/audit_report.json` -> `road_model.frames == []` while HTML shows "Frames analysed 72" |
`model_dump_json(exclude={"road_model": {"frames"}})` removes the whole list |
Keep a compact per-frame list or at least `n_frames_analysed` |
`report/builder.py:write_all_outputs` - add `summary.n_frames = len(rm.frames)` (schema field) and/or dump frames with `exclude={"geo": {"speed_mps", "heading_deg", "hdop"}}` - 72 frames is ~10 kB.

**QA-19: Methodology text reports the requested, not the effective, sampling interval** | **Low** |
`cli sv.mp4 --interval 0.2 --max-frames 20` |
Frames were thinned to one per 3.6 s but `methodology.sampling` says "20 frames at 0.2s" |
Report the effective interval |
`pipeline.py:audit` - compute `eff = (frames[-1].t - frames[0].t) / max(1, len(frames) - 1)` and print that; `ingest/media.py:_extract_frames_ffmpeg` - return the thinned `interval_s` (it already recomputes it) e.g. via `media.extra["effective_interval_s"]`. Also replace the `print()` in `extract_frames` fallback with `log.warning`.

**QA-20: Rotation handling only works on the ffmpeg path** | **Low** |
`cli rotated2.mp4` (display-matrix rotation 90) passes because ffmpeg auto-rotates; `ingest/media.py:_apply_rotation` is a no-op stub used by the OpenCV fallback |
If ffmpeg extraction fails (e.g. HEVC/odd container) the fallback yields unrotated frames while `probe_media` has already swapped width/height -> camera intrinsics built for the wrong aspect |
Both paths deliver upright frames consistent with `MediaMeta` |
`ingest/media.py:_apply_rotation` - implement `cv2.rotate` per `rot` (90 -> `ROTATE_90_CLOCKWISE`, -90/270 -> counter-clockwise, 180) and only skip when `img.shape` already matches `(media.height, media.width)`; add a test with a display-matrix fixture forcing the OpenCV path.

**QA-21: Perception gaps visible on the synthetic corridor (for the eval backlog)** | **Low** |
drive run vs ground truth; harness |
Unmarked hump @520 m missed entirely (so no "unmarked hump" rule can ever fire on it); pothole recall 0.59 (13 FN / 32) in the harness; false `sign_mandatory` @347 m (conf 0.52, 2 obs); duplicate `pole` @118 m (the signal mast); carriageway width only 68 % within 0.3 m; line width 54 % within 0.06 m |
Track these in docs/EVALUATION.md with targets |
`perception/classical.py` (hump detector: accept un-painted bars by shading/edge profile), `perception/fusion.py` (merge `pole` within 3 m of a `traffic_signal`), `docs/EVALUATION.md`.

**QA-22: API runs every upload immediately with no queue, size or concurrency limit** | **Low** |
two concurrent uploads both ran at once (fine on 4 cores); N uploads = N simultaneous pipelines in the uvicorn worker's threadpool, uploads are spooled to disk unbounded |
A `MAX_CONCURRENT_JOBS` semaphore / simple FIFO queue, an upload size cap, and `status: queued` positions |
`api/app.py:_run_job` - `threading.Semaphore(int(os.environ.get("CFI_MAX_JOBS", 1)))` around `audit()`; `create_audit` - reject `Content-Length` above `CFI_MAX_UPLOAD_MB`; expose `queue_position` in `GET /api/audits/{id}`.

---

## Regression re-run on the mutated working tree (05:58 UTC)

See the end of this file for the appended result of `pytest` + the drive audit + `check_outputs.py` on the tree
after the concurrent edits to `report/builder.py`, `report/pdf.py`, `report.html`, `schemas.py`.
