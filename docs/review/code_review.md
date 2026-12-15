# `cfi_road_auditor` correctness review

Scope: every module listed in the brief (pipeline, roadmodel, schemas, config, cli, batch, corridor, ingest/*, geometry/*, perception/*, rules/*, scoring, report/*, vlm, api, eval/*, tests). Review only; no source files were changed. Claims marked **verified** were checked by executing the arithmetic with numpy / the standard library (no venv with the project deps exists).

Counts: **3 blocker, 12 major, 15 minor, 9 nit** (39 findings) + 9 rules that can never fire + 2 rules whose guard is vacuous.

---

## 1. Findings (sorted by severity)

Column "Fix" is inline when short; `-> see S<n>` points to a snippet in section 2.

| ID | Sev | File:line | What is wrong | Concrete failure scenario | Fix |
|---|---|---|---|---|---|
| B1 | **blocker** | `pipeline.py:82`, `cli.py:106`, `batch.py:159`, `api/app.py:56` | No-GPS chainage uses `assumed_speed_kmph` default **30 km/h regardless of `survey_mode`**: `estimate_chainage_without_gps(frames, assumed_speed_kmph=float((context or {}).get("assumed_speed_kmph", 30.0)))`. Walk surveys (smart glasses, the primary walk use-case) have no GPS by default. | 10-min footpath walk -> `length_m = 600 s x 8.33 m/s = 5000 m` (real ~750 m). **Verified**: score for 5 findings x risk 10 is 54.5 at 750 m but 88.9 at 5000 m; star band 2 -> 4; `PAV-002` density /km is 6.7x too low; 100 segments of 50 m with ~6 frames each; report says "5000 m surveyed". | `-> S1` (mode-dependent default: 4.5 km/h for walk; only honour an explicit user value). |
| B2 | **blocker** | `ingest/gps.py:339-349` (`sync_track_to_frames`), `gps.py:198-201` (`_to_track`) | Track/video time overlap is never checked. `np.interp(fr.t, ts, ch)` clamps, so every frame outside `[ts[0], ts[-1]]` gets chainage `0` or `ch[-1]`; `interpolate_at` likewise returns the first/last fix. GPX time is aligned to `media.captured_at` with no sanity check (naive GPX times are assumed UTC; EXIF `captured_at` is local time; Android `creation_time` is often the *end* of recording). | A GPX logger started 2 min after the video: first 120 frames all at chainage 0 / same geo -> one segment holds 120 frames, density rules see a 0-m-long section. A GPX in IST without tz: track t is -19800 s..., **all** frames clamp to `ch[-1]`, `length_m == track length`, every asset/finding at the same chainage and geo, yet `methodology.positioning` says "GPS track with N fixes". **Verified**: `np.interp([30,60,120],[0,10,20],[0,50,100]) == [100,100,100]`. | `-> S2` (overlap check; fall back to relative alignment with a logged warning; flag `positioning` as degraded). |
| B3 | **blocker** | `rules/engine.py:275-286` (`_chk_asset_presence`), `rules/data/irc_rules.yaml:450` (SGN-005), `pipeline.py:30-31` | `SGN-005` passes the capability gate because `sign_mandatory` is in `CLASSICAL_ASSETS`, but `alt_assets` are only counted `if a.attributes.get("text")`, and the classical sign detector never sets `text`. Result: with classical-only perception (the default install) the rule is **always** `non_compliant` once `length_m >= 1000`. | Any >= 1 km drive without `yolo_sign`/VLM gets a medium/probable (risk 10) "No speed limit sign on surveyed length" finding even when a speed-limit ring was seen and classified `sign_mandatory`. Systematic false positive in every default report. | `-> S3` (gate on the ability to read text: `sign_speed_limit` capability or `use_ocr`/VLM, else `not_assessed`). |
| M1 | major | `pipeline.py:279-294` (`_promote_vlm_metrics`), `roadmodel.py:105-113` | `pedestrian_per_frame` is *always* written by the moving-count loop (0.0 when no `yolo_general`), so the guard `"pedestrian_per_frame" not in seg.metrics` is never true and VLM `pedestrians_on_carriageway` is never promoted. VLM `cars/two_wheelers/cyclists/animals/autos` counts are never mapped at all. | `--vlm` without COCO weights: PED-001 (critical/frequent) requires `pedestrian_per_frame >= 0.2` -> always skipped -> `not_assessed` even when Claude reports 5 pedestrians on the carriageway in every frame. XS-005, PED-010, RSH-004, NMT-001 likewise blind to VLM counts. | Only emit `*_per_frame` from moving counts when a detector that produces that class ran, and map VLM counts: `-> S4`. |
| M2 | major | `perception/fusion.py:188-191` | Numeric-attribute median treats `bool` as numeric (`isinstance(True, int)`), so `marked`, `working`, `dashed`, `yellow`, `signed` become floats. A mixed cluster `[True, False]` -> `0.5`. | VLM says hump unmarked (`marked=False`), classical detects the same hump (classical only ever emits `marked=True`): asset attr = `0.5`; SGN-002 check `0.5 == False` is **False** -> critical finding silently suppressed. Same for INT-002 `working`. **Verified**: `np.median([True,False,True]) -> 1.0`, `0.5 == False -> False`. | `if isinstance(v, bool) or not isinstance(v, (int, float)): continue` in the median loop; keep majority vote for bools: `attrs[k] = sum(vals) * 2 > len(vals)`. |
| M3 | major | `irc_rules.yaml:737` (NMT-001), `engine.py:348-349` | `requires_count_zero: cycle_track` — `cycle_track` is not an `AssetType`; `seg.counts.get("cycle_track", 0)` is always 0, so the suppression never applies. PED-010 (`guardrail`) has the same shape: guardrail is VLM-only, so without VLM the guard is vacuous too. | Any urban arterial with > 0.5 cyclists/frame gets "Cyclists sharing high-speed carriageway without NMT lane" even if a cycle track is in view. | Add `CYCLE_TRACK = "cycle_track"` to `AssetType` + VLM schema field, and make `requires_count_zero` honour capabilities: `if not self._can_detect(rm, chk["requires_count_zero"]): return [], "not_assessed", ...`. |
| M4 | major | `irc_rules.yaml:312` (PED-004), `engine.py:346-347`, `roadmodel.py:121` | `requires_flag_false: has_footpath` — `has_footpath` is `False` both when "no footpath" and when "footpath not assessed" (every drive survey without VLM). COCO `person` counts include people on the footpath. | Busy urban drive, no VLM: every segment with > 1.5 persons/frame yields PED-004 "Pedestrians walking on carriageway" (high/frequent, risk 16) from pavement pedestrians. Dominates the score. | Add `requires_flag_true: footpath_assessed` support, or in `_chk_segment_metric`: `if "requires_flag_false" in chk and (seg.flags.get(chk["requires_flag_false"]) or not seg.flags.get("footpath_assessed")): continue` (rule-specific: make it a yaml key `requires_flag: {footpath_assessed: true, has_footpath: false}`). |
| M5 | major | `perception/yolo.py:78, 98` | Damage role default is `AssetType.POTHOLE`; `_map_label` falls back to it for any unmapped class (RDD `D01`, `D11`, `D43/D44` variants with other spellings, `Repair`, `Block crack`, `Rutting`...). | A damage model with a `Repair` or `D11` class: every such box becomes a pothole, PAV-001 severity by size (`critical` above 0.45 m) -> inflated critical findings. | `self.default = {"general": UNKNOWN, "damage": UNKNOWN, "sign": SIGN_UNKNOWN}` and skip `UNKNOWN` for all roles (`if asset == AssetType.UNKNOWN: continue`), logging the unmapped label once. |
| M6 | major | `roadmodel.py:72-77` | `n_seg = ceil((length + 1e-6) / segment_len)` is off by one when `length` is an exact multiple of `segment_len`: a zero-length trailing segment `[L, L]` is created and the last frame lands in it. | **Verified**: `length=100, seg=50 -> 3 segments [(0,50),(50,100),(100,100)]`; `length=6*(30/3.6)=50.0 -> [(0,50),(50,50)]`. With time-based chainage this happens whenever `(n_frames-1) x v` hits a multiple of 50 (every 40 frames at 4.5 km/h). The degenerate segment gets single-frame metrics, its own findings (`chainage_m == chainage_end_m`), a DXF box and a table row. | `n_seg = max(1, int(math.ceil(length / segment_len - 1e-9)))` and keep the last-segment inclusive test on line 77. |
| M7 | major | `ingest/gps.py:154-155` (`parse_nmea`) | Operator precedence: `float(f[3][:2]) + float(f[3][2:]) / 60 * sign` applies the hemisphere sign to the minutes only. | **Verified**: `3352.123,S` -> `+32.13` instead of `-33.87`. Wrong by 2 x degrees for any S/W fix (not India, but silent). | `lat = (float(f[3][:2]) + float(f[3][2:]) / 60) * (1 if f[4] == "N" else -1)`; same for lon. |
| M8 | major | `pipeline.py:252-276` (`calibrate_height_from_zebra`) | `if len(hints) >= 1:` — a single zebra observation (from one frame, `n_stripes >= 4`) rescales camera height by up to +-40 % (`0.6 < hint < 1.6`, clip 0.8–2.5 m). Every IPM width/size/range in the audit then scales with it. | One false zebra (tactile paving, a row of white kerb blocks, a faded hump pattern measuring period 1.5 m) -> height 1.3 -> 0.87 m, lane widths read 33 % narrow -> XS-001/XS-002 fire on the whole corridor. | Require `len(hints) >= 3` and an IQR check: `q1,q3 = np.percentile(hints,[25,75]); if q3-q1 > 0.15: return cam`. Log the per-frame hints. |
| M9 | major | `perception/fusion.py:84-96` (`_FRAME_HALF`), `api/app.py:80` | Module-level mutable dict shared by all audits. FastAPI runs sync `BackgroundTasks` in a thread pool, so two uploads run `audit()` concurrently; job B's `set_frame_half_widths` clears/overwrites job A's table mid-`fuse` (frame indices overlap: both start at 0). | Pole `lateral_offset_m` (RSH-001 clear-zone rule) computed from the other job's carriageway widths; nondeterministic findings under load. | Pass the table explicitly: `fuse(..., frame_half_widths: Dict[int,float])` -> `localise(det, fr, ipm, half)`; delete the globals. Also serialise jobs (`ThreadPoolExecutor(max_workers=1)`) until the pipeline is re-entrant. |
| M10 | major | `pipeline.py:127-133` | VLM cache: `jp.read_text()` has no `encoding=`; on Windows (cp1252) a Claude JSON containing a non-Latin-1 character (₹, Devanagari place name in `auditor_notes`) raises `UnicodeDecodeError`, caught by the bare `except: continue`, so the frame's checklist is **silently dropped** and `vlm_used` may stay `False`. | Reviewed/offline VLM results disappear from the report on Windows with no warning; capabilities fall back to classical. | `jp.read_text(encoding="utf-8")` and `log.warning("bad VLM json %s: %s", jp, e)` instead of a silent `continue`. Same for `_load_frame_manifest` (`mp.read_text()`), `load_track` json branch (`Path(path).read_text()`), `batch.py:188,195` (`write_text` without encoding). |
| M11 | major | `rules/engine.py` + producers (see section 3) | Nine rules reference attrs/metrics/assets that no code path produces; they are reported `not_assessed` forever, inflating `not_assessed_rules` and hiding that the rule DB is partly fictional. | Coverage % is permanently depressed; the checklist items mapped only to those rules (5.11 n50 PRK-001, 5.14 n60 SPD-001 half, 5.5 n24 SGN-008) can never become satisfactory/deficient. | Either implement the producers (S5 for `n_lines`, speed p85, parked vehicles) or remove/mark the rules `manual`. Add the consistency test in section 5 (#9). |
| M12 | major | `perception/fusion.py:148` | `if ... d.chainage_m > max_chainage + 40.0: continue` with `max_chainage == 0` for a single photo (and for the last frames of a video) drops every detection localised more than 40 m ahead. | Photo of a junction: the signal head at 45 m (`range_from_width` on a 0.35 m head) and the STOP sign at 50 m are discarded; PED-008/INT-001 run with no signal asset. | Use a range-based cut instead: drop only when `(d.ground_xy_m or (0, fwd))[1] > 80` (already enforced by `physically_plausible` for road-plane items); or `max_chainage + 80`. |
| m1 | minor | `pipeline.py:30-35` | Capability sets lag the label maps: `DAMAGE_ASSETS` lacks `zebra_crossing`, `lane_line`, `speed_hump`, `waterlogging`, `open_manhole`, `patch` (all produced by `RDD_MAP`); `COCO_ASSETS` lacks `parked_vehicle`, `hawker_encroachment`, `median` (produced by `COCO_MAP`). | With a damage model that has an `open manhole` class and none seen, PAV-005 reads `not_assessed` instead of `compliant`. | Derive the sets from the maps: `DAMAGE_ASSETS = {a.value for a in RDD_MAP.values()}` etc. |
| m2 | minor | `api/app.py:119-124`, `84-116` | `startswith(str(job_dir))` has no trailing separator (job `abc` can read `abcdef/`); `job_id` is never validated so `..` reaches `JOBS_DIR/../report/...`; `name=".."` resolves to a directory and `FileResponse` 500s. | Cross-job evidence read when ids share a prefix; noisy 500s. | `if not re.fullmatch(r"[0-9a-f]{12}", job_id): raise HTTPException(404)`; `p.is_relative_to(job_dir)` (py3.9+) and `p.is_file()`. |
| m3 | minor | `api/app.py:50-66` | `async def create_audit` does blocking `shutil.copyfileobj` of a multi-GB upload on the event loop; no size limit; no job concurrency limit; `_jobs` is read outside `_lock` at line 42. | Server unresponsive during uploads; N concurrent 4K audits exhaust RAM. | Make the handler `def` (threadpool) or `await run_in_threadpool`; cap `Content-Length`; single-worker executor for `_run_job`. |
| m4 | minor | `eval/synth_video.py:276-279` | `os.replace(vp, tmp)`; `os.system(ffmpeg ...)` return code ignored; `os.remove(tmp)` — if ffmpeg is missing or fails the only rendered video is deleted. Shell string is built from an unquoted-safe but still shell-interpolated path. | Fixture regeneration on a box without ffmpeg silently produces no `.mp4`. | `rc = subprocess.run([...], capture_output=True).returncode; if rc != 0: os.replace(tmp, vp) else: os.remove(tmp)`. |
| m5 | minor | `rules/engine.py:55-64` (`evaluate_checklist`) | `statuses == {"not_applicable"}` falls through to `not_assessed`. | Rural road: item 42 (PED-005 n/a) shows "not assessed" though nothing could be assessed by design. | Add `elif statuses <= {"not_applicable"}: status = "not_applicable"` (and a matching `ChecklistItem.status` value). |
| m6 | minor | `rules/engine.py:335-357`, yaml 133/146/159 | `segment_metric` ignores `min_conf` (`XS-002: min_conf 0.5`, `XS-003/004: 0.3`); measurement confidence is never carried into `seg.metrics`. | Low-confidence carriageway widths (0.2) trigger XS-002 like high-confidence ones. | Store per-metric confidence (`seg.metric_conf[k] = median(conf)`) in `build_road_model` and skip when below `chk.get("min_conf", 0)`. |
| m7 | minor | `ingest/media.py:128, 137, 197, 233` | `float(fmt.get("duration") ...)` / `int(vs.get("nb_frames") ...)` crash on ffprobe's literal `"N/A"`; `interval_s <= 0` -> `ZeroDivisionError` (not validated in `SamplingConfig`); `fps=1/{interval_s}` breaks for values printed in scientific notation. | `--interval 0` crashes after a full ffmpeg attempt; some MKV/TS files abort in `probe_media`. | `def _num(x, d=0.0): try: return float(x) except: return d`; `Field(gt=0)` on `frame_interval_s`; format `f"fps=1/{interval_s:.6f}"`. |
| m8 | minor | `ingest/media.py:18, 96-99` | `.heic` is in `IMAGE_EXT` but OpenCV cannot decode HEIC -> `ValueError("Cannot read image")`. | iPhone default photos fail with a misleading error. | Decode via `pillow-heif` when available, else raise a specific message ("convert HEIC to JPEG"). |
| m9 | minor | `pipeline.py:79-82`, `report/geo.py:183-185` | A 1-fix track (photo EXIF, QuickTime single fix) is ignored for geo (`len(track) >= 2`), so findings carry no `geo`; yet `write_geojson` emits a `LineString` with **one** coordinate (invalid GeoJSON). | Photo audits are not geo-referenced although the fix exists; QGIS rejects the file. | `if len(track) == 1: for fr in frames: fr.geo = track[0]`; in geo.py `if len(rm.track) >= 2:` for the LineString, else a Point. |
| m10 | minor | `pipeline.py:88`, `geometry/camera.py:47-55` | `guess_hfov` prefers the device DB over the user's `--hfov`; the CLI/API value is only a fallback default, indistinguishable from "unset". | `--hfov 90` for a wide dashcam labelled `samsung` in metadata is silently replaced by 24 mm-eq (~70°). | Add `hfov_locked: bool` (like `height_locked`) or treat `cfg.camera.hfov_deg != 70.0` as explicit. |
| m11 | minor | `batch.py:189-195`, `report/pdf.py` | `write_text(...)` without `encoding` for the Markdown index (crashes on Windows with non-ASCII media names); reportlab Helvetica cannot render Devanagari/₹ in `--location`/titles (black boxes). | `cfi-batch` dies at the very end after hours of work. | `encoding="utf-8"`; register a Unicode TTF (DejaVuSans) in `write_pdf`. |
| m12 | minor | `tests/test_vlm_and_reports.py:53-54`, `perception/registry.py:269-272` | Test sets `yolo_weights="__none__"` then `None`, but `_resolve(None, role)` still auto-loads `data/models/cfi_damage.pt` / `cfi_signs.pt` when `ultralytics` is installed -> the "classical" end-to-end test runs two YOLO models (slow, nondeterministic). | CI with the `ml` extra behaves differently from CI without it. | Add `PerceptionConfig.auto_weights: bool = True` and set it `False` in the test (skip `WELL_KNOWN` scan when False). |
| m13 | minor | `tests/test_core.py:65` | The engine test hand-writes `metrics={"n_lines": 2}`, a metric the pipeline never produces (see MRK-006 in section 3), so the test green-lights a rule that is dead in production. | Dead rule stays undetected. | Drive the test through `build_road_model(...)` with a realistic `frame_metrics` dict, or add the producer/consumer consistency test (section 5 #9). |
| m14 | minor | `rules/engine.py:428-442` (`_merge_adjacent`), `:161` | Merged segment findings keep the first segment's severity/risk and the counter was incremented for each pre-merge finding, so `finding_id`s have gaps (`-XS-01`, `-XS-05`). Merge only joins exactly-touching segments; the zero-length segment from M6 breaks the chain. | Numbering gaps confuse auditors reconciling registers. | Number findings after merging (assign ids in `evaluate()` once `findings` is final). |
| m15 | minor | `roadmodel.py:88, 102` | Measurements/assets exactly on a boundary (`<= s1 + 1e-6`) are counted in two segments. | An asset at chainage 50.0 appears in S001 and S002 counts; `has_zebra` true in both. | Use half-open intervals `s0 <= x < s1` (inclusive only for the last segment), matching the frame assignment on line 77. |
| n1 | nit | `pipeline.py:96`, `geometry/camera.py:234` | Walk-mode comment/guard accepts VP pitch 5–25° but `calibrate_pitch_from_frames` only returns pitches in −6..18°, so the effective window is 5–18°. | Head-worn cameras pitched 20° keep the 2° default silently. | Pass the acceptance window into `calibrate_pitch_from_frames(..., pitch_range=(5, 25))`. |
| n2 | nit | `rules/engine.py:198-201` | `detail=f"needs a {req_mode} survey (camera on the carriageway)"` is wrong text when `req_mode == "walk"`. | Misleading compliance detail. | `"(camera on the carriageway)" if req_mode == "drive" else "(camera on the footpath)"`. |
| n3 | nit | `pipeline.py:36`, `:175-177`, `roadmodel.py:66-68` | `__import__("cfi_road_auditor.schemas", ...)` instead of the already-imported `AssetType`; a `for ... pass` loop; a `for p in track: if ...: pass` stub. | Dead code / confusing. | `VLM_ASSETS = {a.value for a in AssetType}`; delete the loops (or implement S5). |
| n4 | nit | `report/tables.py:114`, `report/templates/report.html:41` | `round(f.chainage_end_m, 1) if f.chainage_end_m else ""` drops `0.0`; `rm.media.path.split('/')` shows the full path on Windows. | Cosmetic. | `is not None`; `os.path.basename`. |
| n5 | nit | `perception/classical.py:686-687` | Every classical detection gets an empty `frame_metrics: {}` attribute that is stripped again in fusion and otherwise only bloats JSON. | Noise in `audit_report.json`. | Delete the loop. |
| n6 | nit | `rules/engine.py:85-99` (`_cmp`) | `tolerance` only applies to `<` and `>`; `<=`, `>=`, `outside` ignore it (SGN-003 passes `tolerance: 0.0` so harmless today). | Future rule authors will assume it works. | Apply `tol` uniformly or reject it for unsupported ops at load time. |
| n7 | nit | `perception/yolo.py:56-63` | Substring fallback: COCO `hot dog` -> `ANIMAL` (`"dog" in "hot dog"`), sign label `Bus stop` -> `SIGN_STOP`. | Rare mislabels. | Match whole words (`re.search(rf"\b{re.escape(k)}\b", low)`) and prefer the longest key. |
| n8 | nit | `cli.py:92`, `config.py:39` | CLI default `--max-frames 600` vs `SamplingConfig.max_frames = 1500`; `resize_long_edge` not exposed. | API/CLI/batch sample differently from library use. | Single source of truth: `default=SamplingConfig().max_frames`. |
| n9 | nit | `ingest/media.py:189` | `print(...)` instead of `log.warning` on ffmpeg fallback. | Lost in batch logs. | `logging.getLogger("cfi").warning(...)`. |

---

## 2. Fix snippets

### S1 — walk-mode assumed speed (`pipeline.py:82`)

```python
DEFAULT_ASSUMED_SPEED = {"drive": 30.0, "walk": 4.5}

def _assumed_speed(cfg: AuditConfig, context: Optional[Dict]) -> float:
    v = (context or {}).get("assumed_speed_kmph")
    return float(v) if v is not None else DEFAULT_ASSUMED_SPEED[cfg.survey_mode]

# in audit():
speed = _assumed_speed(cfg, context)
ctx_speed_note = speed
...
    frames = estimate_chainage_without_gps(frames, assumed_speed_kmph=speed)
```

and in `cli.py` / `batch.py` / `api/app.py` make the argument optional (`default=None`) so an unset value means "mode default", and the positioning string uses `speed`.

### S2 — GPS/video alignment sanity (`ingest/gps.py`)

```python
def sync_track_to_frames(frames, track, media_duration_s=None):
    if len(track) < 2:
        return frames
    ts = np.array([p.t for p in track]); ch = cumulative_chainage(track)
    dur = media_duration_s if media_duration_s is not None else (frames[-1].t if frames else 0.0)
    overlap = min(ts[-1], dur) - max(ts[0], 0.0)
    if overlap < 0.5 * max(dur, 1.0):
        log.warning("GPS track covers %.0f%% of the video (track %.0f..%.0f s, video 0..%.0f s); "
                    "re-aligning track start to video start", 100 * max(overlap, 0) / max(dur, 1), ts[0], ts[-1], dur)
        shift = ts[0]
        for p in track: p.t -= shift
        ts = ts - shift
    for fr in frames:
        if not (ts[0] - 2.0 <= fr.t <= ts[-1] + 2.0):
            continue                      # leave chainage None: pipeline fills by time-extrapolation
        fr.geo = interpolate_at(track, fr.t)
        fr.chainage_m = float(np.interp(fr.t, ts, ch))
    return frames
```

Then in `pipeline.audit()` fill `None` chainages by extrapolating the last known speed and set `methodology["positioning"]` to "GPS (partial, N% coverage)" when any frame was extrapolated.

### S3 — SGN-005 capability gate (`rules/engine.py:_chk_asset_presence`)

```python
def _chk_asset_presence(self, rule, chk, rm, assets_by):
    ...
    alts = chk.get("alt_assets", [])
    can_text = bool(rm.context.get("capabilities", {}).get("sign_speed_limit")) or rm.context.get("vlm_used")
    if not self._can_detect(rm, chk["asset"]) and not (alts and can_text):
        return [], "not_assessed", f"no loaded detector / VLM pass can read '{chk['asset']}' (needs sign model, OCR or VLM)"
    n = len(assets_by.get(chk["asset"], []))
    if can_text:
        for alt in alts:
            n += len([a for a in assets_by.get(alt, []) if a.attributes.get("text")])
```

(`ctx["vlm_used"] = vlm_used` in `pipeline.audit`.)

### S4 — VLM counts and honest `*_per_frame` (`roadmodel.py:105-113`, `pipeline._promote_vlm_metrics`)

```python
# roadmodel: only emit a moving-count metric when the class is detectable
caps = (context or {}).get("capabilities") or {}
for k, v in mv.items():
    if v and (not caps or caps.get(k)):
        seg.metrics[f"{k}_per_frame"] = float(np.mean(v)); seg.counts[f"{k}_max"] = int(np.max(v))

# pipeline._promote_vlm_metrics: map VLM counts when the detector-based metric is absent
VLM_COUNT_MAP = {"pedestrians_on_carriageway": "pedestrian_per_frame", "two_wheelers": "motorcycle_per_frame",
                 "cars": "car_per_frame", "cyclists": "cyclist_per_frame", "animals": "animal_per_frame",
                 "autos": "auto_rickshaw_per_frame"}
for src, dst in VLM_COUNT_MAP.items():
    if src in seg.metrics and dst not in seg.metrics:
        seg.metrics[dst] = seg.metrics[src]
```

### S5 — producers for the dead metrics (`roadmodel.py`)

```python
# per frame (inside the frame_metrics loop)
if "n_lines" in m:
    meas.append(Measurement(name="n_lines", value=float(m["n_lines"]), unit="count", chainage_m=ch, confidence=0.5,
                            method="ipm", frame_index=fr.index, geo=fr.geo))
# GPS speed (replace the `pass` stub on lines 66-68)
if len(track) >= 5:
    sp = [(ch_i, p.speed_mps * 3.6) for ch_i, p in zip(cumulative_chainage(track), track) if p.speed_mps is not None]
    for ch_i, v in sp:
        meas.append(Measurement(name="speed_kmph", value=float(v), unit="km/h", chainage_m=float(ch_i), confidence=0.6, method="gps"))
# in the per-segment aggregation
elif k == "speed_kmph":
    seg.metrics["speed_kmph_p85"] = float(np.percentile(v, 85))
elif k == "n_lines":
    seg.metrics[k] = float(np.percentile(v, 75))      # "no lines" means most frames saw none
```

Parked vehicles: add `AssetType.PARKED_VEHICLE` to the per-frame count list (`roadmodel.py:108`) and to `fusion.MOVING` (it is a per-frame exposure, not a de-duplicable asset).

---

## 3. Rules that can never fire

"Never" = no producer anywhere in the package for the attr/metric/asset the check reads, so `_eval_rule` always returns `not_assessed` (or, where noted, the guard is vacuous and the rule over-fires).

| Rule | Check input | Why it can never fire |
|---|---|---|
| **MRK-006** | `segment_metric n_lines` | `ClassicalDetector.last_metrics` contains `n_lines` (`classical.py:229,684`), but `build_road_model` (`roadmodel.py:35-59`) never turns it into a `Measurement`; no VLM metric is named `n_lines`. The unit test hand-sets it (`tests/test_core.py:65`). |
| **PRK-001** | `segment_metric parked_vehicle_per_frame` | `PARKED_VEHICLE` is not in `fusion.MOVING` and not in the per-frame count list (`roadmodel.py:108`); VLM `parked_vehicle` hazards become assets, never a per-frame metric. |
| **SPD-001** | `segment_metric speed_kmph_p85` | The only place GPS speed is touched is the `pass` stub at `roadmodel.py:66-68`; `speed_profile()` in `geometry/road.py` is never called. |
| **XS-006** | `segment_metric median_width_m` | No detector, metric or VLM schema field produces a median width (`CHECKLIST_SCHEMA.carriageway` has `median_type` only). |
| **SGN-008** | `asset_attr sign_* .plate_size_m` | Classical signs emit `plate_px` (`classical.py:460`), never a metric plate size; VLM sign objects have `text/condition/mounting_height_m/side` only. |
| **SGN-009** | `asset_attr sign_* .lateral_offset_m` | `lateral_offset_m` is set only for `POLE/STREET_LIGHT/TREE` (`fusion.py:77-79`). Signs carry `lateral_m` but no offset from the carriageway edge. |
| **PED-013** | `asset_attr wrong_side_vehicle.where` | `WRONG_SIDE_VEHICLE` is in `fusion.MOVING` (`fusion.py:28`), so `fuse()` skips it at line 144; it never becomes an `Asset`, including from the VLM `wrong_side_vehicle` hazard. |
| **PED-001** (without `yolo_general`) | `segment_flag footpath_assessed` + `requires_metric_any pedestrian_per_frame >= 0.2` | `pedestrian_per_frame` is 0.0 from the (empty) moving counts and the VLM count is never promoted (M1). Fires only when COCO weights are loaded. |
| **SGN-002** (without VLM) | `asset_attr speed_hump.marked == false` | The classical hump detector detects humps *by their markings* and always sets `marked: True` (`classical.py:301`); YOLO `speed bump` sets no `marked` attr (skipped as `None`). Only VLM can supply `False`, and M2 can turn it into `0.5`. |

Vacuous guards (rule fires when it should be suppressed): **NMT-001** (`requires_count_zero: cycle_track`, not an `AssetType`) and **PED-010** (`requires_count_zero: guardrail`, VLM-only) — see M3.

VLM-only rules (correctly `not_assessed` without `--vlm`, listed for completeness): PAV-005, PAV-006, PAV-007, PED-003, PED-007, PED-009, PED-012, SGN-007, INT-002, RSH-002, RSH-003, BUS-001, WZ-001, WZ-002, DRN-001, TC-003.

---

## 4. Dead or unreachable code

| Location | Item |
|---|---|
| `pipeline.py:175-177` | `for k, m in frame_metrics.items(): for src_k, dst_k in (...): pass` — no-op loop. |
| `pipeline.py:36` | `VLM_ASSETS` built via `__import__` although `AssetType` is already imported on line 23. |
| `roadmodel.py:66-68` | `for p in track: if p.speed_mps is not None: pass` — speed stub (SPD-001 depends on it). |
| `perception/fusion.py:39` | `MIN_OBS_FOR_ASSET` never read. |
| `perception/fusion.py:99-105` (`_side` bbox branch) | Reached only for detections without `ground_xy_m`; fine, but `cam.width_px` is the *original* camera width while bboxes are in resized-frame pixels — harmless only because `build_camera` is called with the resized frame size. Note for future refactors. |
| `geometry/road.py:56-58` (`min_curve_radius`), `:174-177` (`speed_profile`) | Never called. |
| `geometry/camera.py:240-245` (`scale_from_known_width`) | Never called (the zebra scale path uses `last_scale_hint` instead). |
| `geometry/camera.py:235` | `yaw_deg` is estimated and stored but `IPM` ignores yaw. |
| `ingest/media.py:256-259` (`_apply_rotation`) | No-op body; the OpenCV fallback never rotates (relies on OpenCV's auto-orientation; frames from a non-FFmpeg backend would be unrotated while `MediaMeta` swaps w/h). |
| `ingest/media.py:271-285` (`crop_evidence`) | Never called (`report/annotate.annotate_finding` is used instead). |
| `ingest/gps.py:172-185` (`extract_gpmf_track`) | Reached only if the optional `gpmf` package is importable, and then effectively dead: `enumerate(d.latitude and zip(...) or [])` evaluates the truthiness of a numpy array (`d.latitude`), which raises `ValueError: truth value of an array ... is ambiguous` for any block with more than one fix; the bare `except` swallows it and returns `[]`. Fix: `if len(d.latitude) == 0: continue` then `zip(d.latitude, d.longitude, d.altitude)`. GoPro embedded GPS is therefore never used. |
| `report/annotate.py:37-49` (`annotate_assets_frame`) | Never called. |
| `perception/base.py:18`, `yolo.py:81-82` (`warmup`) | Never called. |
| `config.py` | `SamplingConfig.frame_interval_m`, `PerceptionConfig.use_ocr`, `seg_weights`, `AuditConfig.keep_frames`, `authority`, `auditor` are never read (frames are never deleted; the report never shows auditor/authority). |
| `schemas.py` | `Detection.track_id`, `Measurement.uncertainty`, `Segment.start_geo/end_geo` consumers exist only for `start_geo` in findings; `MediaMeta.has_embedded_gps` is set (and is wrong: `True` for any data/subtitle stream such as iPhone `tmcd`) but never read. |
| `vlm/claude_vision.py:181-189` | `vlm_lighting_adequate`, `vlm_markings_faded`, and the `two_wheelers/cars/cyclists/animals/autos` counts are emitted but consumed by no rule (M1). |
| `irc_rules.yaml:8,11` | Documented check types `asset_size` and `asset_forbidden_near` have no `_chk_*` implementation (would be `not_assessed: unknown check type`). |
| `eval/synth_video.py:245` | `write_gpx(..., start_iso=...)` parameter unused (hard-coded `t0`). |
| `perception/classical.py:686-687` | `frame_metrics: {}` attribute added to every detection and stripped again in `fuse`. |
| `api/app.py:16` | `BackgroundTasks` import used; `HTMLResponse` fine; `Optional` used. (`time` used.) No dead imports of note. |

---

## 5. Test gaps (10 concrete cases worth adding)

1. **Walk-mode chainage default** — `audit()` on a 20-frame synthetic sequence with `survey_mode="walk"`, no GPS, no `assumed_speed_kmph` in context: assert `report.summary.length_m == pytest.approx(19 * 4.5 / 3.6, rel=0.01)` and that `methodology["positioning"]` names the speed used. (Catches B1.)
2. **Track/video misalignment** — frames at `t=0..119`, track with `t=120..240`: assert not all `chainage_m` are equal, a warning is logged, and `positioning` is flagged partial; second case: track entirely inside `[30, 60]` -> frames outside keep extrapolated, monotonic chainages. (B2.)
3. **Exact-multiple segmentation** — `build_road_model` with frames at chainage `0, 25, 50, 75, 100` and `segment_len=50`: assert exactly 2 segments, `S002.end_m == 100`, every frame index appears in exactly one `frame_indices`, no segment has `start_m == end_m`. (M6.)
4. **SGN-005 gating** — `RoadModel(length_m=1500, context={"capabilities": detectable_assets(["classical_cv"], False)})` with one `sign_mandatory` asset without `text`: assert compliance status for SGN-005 is `not_assessed`, not `non_compliant`; with `capabilities` including `sign_speed_limit` and an asset with `text="40"` -> `compliant`. (B3.)
5. **Boolean attributes survive fusion** — two `SPEED_HUMP` detections in one cluster with `marked=True` / `marked=False`: assert `asset.attributes["marked"]` is a `bool`, and that `RuleEngine` evaluates SGN-002 deterministically (document the chosen policy, e.g. "any False wins"). (M2.)
6. **`requires_count_zero` honours capabilities / unknown assets** — a segment with `cyclist_per_frame=1.0` and `counts={"cycle_track": 1}` must not fire NMT-001 once `cycle_track` is a real asset; with no VLM capability the rule must be `not_assessed`. Same for PED-010 with a `guardrail` asset. (M3.)
7. **NMEA hemispheres** — `$GPRMC,...,3352.123,S,15112.456,W,...` parses to `(-33.868716, -151.207600)`. (M7.)
8. **VLM pedestrians drive PED-001 without COCO weights** — `frame_metrics={i: {"vlm_footpath_present": 0.0, "vlm_pedestrians_on_carriageway_vlm": 3}}`, `capabilities` from `["classical_cv"]` + VLM: after `build_road_model` + `_promote_vlm_metrics`, `seg.metrics["pedestrian_per_frame"] == 3.0` and PED-001 is `non_compliant`. (M1.)
9. **Rule DB consistency** — parametrised over `load_rules()["rules"]`: every `check.asset`, `requires`, `alt_assets`, `count_zero`, `requires_count_zero` is an `AssetType` value; every `metric`/`attr`/`flag` is in a `PRODUCED_METRICS` / `PRODUCED_ATTRS` / `PRODUCED_FLAGS` registry exported by `roadmodel`/`classical`/`fusion`/`claude_vision`. This single test flags all nine rules in section 3 and prevents regressions.
10. **Concurrency / re-entrancy of fusion** — run `fuse()` for two different frame sets concurrently in two threads (or simply call `set_frame_half_widths` for set B between `localise` calls of set A) and assert `lateral_offset_m` of set A's poles equals the single-threaded result. After the S-fix this becomes a pure-function test. (M9.)

Bonus candidates: ffmpeg extraction of a 0.4 s clip and of a 1279x719 clip (expect >= 1 frame, even output dims, `t == 0`); API `GET /api/audits/../report` and `/evidence/..` return 404 (m2); unknown damage-model class is not emitted as a pothole (M5); `calibrate_height_from_zebra` with a single outlier hint leaves `height_m` unchanged (M8).
