# Setting up CFI Road Auditor

## Option A - run it on a laptop (technical users)

Requirements: Python 3.10+, ffmpeg, 8 GB RAM. A GPU is optional (CPU processes a 3-minute phone video in 2-4 minutes).

```bash
git clone https://github.com/krishnajain-afk/Road-auditor.git
cd Road-auditor
python3 -m venv .venv && source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[ml,api,vlm,dev]"
# public COCO weights (optional but recommended):
mkdir -p data/models && cd data/models
curl -LO https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8s.pt && cd ../..
python -m pytest -q tests                                     # 41 tests, ~1 minute
```

The trained pothole (`cfi_damage.pt`) and Indian sign (`cfi_signs.pt`) detectors ship in `data/models/`.

### Run an audit

```bash
# footpath walk with smart glasses / hand-held phone
cfi-audit walk.MOV --mode walk --road-class urban_arterial --camera-height 1.55 --camera-pitch 12 \
          --title "MG Road footpath" --location "Gurugram" --out outputs/mg_road

# drive with a dash-mounted phone and a GPX track
cfi-audit drive.mp4 --track drive.gpx --road-class urban_arterial --posted-speed 50 --camera-height 1.3 \
          --out outputs/mg_road_drive

# several videos at once + a corridor summary
cfi-batch --mode walk --out outputs/corridor v1.MOV v2.MOV v3.MOV
python -m cfi_road_auditor.corridor --out outputs/corridor/summary outputs/corridor/*/audit_report.json
```

Outputs: `audit_report.pdf`, `audit_report.html`, `audit_register.xlsx`, `audit_findings.csv`, `audit_findings.geojson`,
`audit_findings.kml`, `audit_strip_plan.dxf`, `audit_report.json`, `evidence/` (annotated frames, pairs, chainage strip).

### The vision checklist pass

The accessibility and footpath rules (kerb ramps, tactile paving, obstructions, trenches, bus shelters, drain gratings)
need the vision pass. Two ways:

1. **Live**: set `ANTHROPIC_API_KEY` and add `--vlm` (about 24 frames per video by default, `--vlm-frames` to change).
2. **Reviewed files**: a folder of `frame_<t>.json` checklists (one per sampled frame, schema in
   `cfi_road_auditor/vlm/claude_vision.py`), passed with `--vlm-cache DIR`. This is how an auditor's own frame review, or a
   previous run, is replayed exactly. The Gurugram reviews are committed under `data/reviews/`.

### Web app

```bash
uvicorn cfi_road_auditor.api.app:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000`, upload, choose *Walk* or *Drive*, download the formats you need. The API is documented at
`/docs` (FastAPI). Set `CFI_WORKERS` to run audits in parallel on a bigger machine, `CFI_MAX_UPLOAD_MB` to cap uploads.

## Option B - a hosted instance for a team (IT / DevOps)

- Any Linux VM with 4+ cores, 16 GB RAM, ffmpeg, Python 3.11. A GPU (T4 or better) makes a 10-minute 4K video a
  2-minute job. Docker: `python:3.11-slim` + `apt-get install ffmpeg` + the pip line above.
- Run `uvicorn ... --workers 1` behind nginx with a 2 GB upload limit; audits are CPU-bound and queue inside the process.
- Persist `outputs/jobs/` (reports) and `data/models/` (weights). No database is required; each job is a folder.
- For public use add authentication at the proxy and purge job folders on a schedule.

## Recording guidance (what makes the audit accurate)

| | Walk (footpath) | Drive (carriageway) |
|---|---|---|
| Camera | Smart glasses or phone at eye level, held steady, pointed 10-15 degrees down along the footpath | Phone on a dash mount at the windscreen centre, about 1.3 m above the road |
| Settings | 1080p or better, 30 fps, landscape or portrait | 1080p, 30 fps, landscape |
| Speed | Normal walking pace, 4-5 km/h | 20-40 km/h, kerb-side lane |
| GPS | Phone GPS logger app writing GPX at 1 Hz (glasses have no track) | Same, or a camera with embedded GPS (DJI SRT is read automatically) |
| Coverage | Both sides of the road, day and after dark | Both directions, day and after dark |
| Tell the tool | `--mode walk`, camera height (eye level, e.g. 1.55 m) | camera height (measure it), posted speed |

## Keeping it current

- Rules live in `cfi_road_auditor/rules/data/irc_rules.yaml` (113 rules) and the IRC:SP:88 mapping in
  `irc_sp88_checklist.yaml`. `python scripts/gen_rule_catalogue.py` regenerates `docs/RULES.md`.
- Detector retraining: `scripts/train_detectors.sh` (put labelled images under `data/datasets/`).
- Accuracy gate: `python -m cfi_road_auditor.eval.harness --n 60 --known-height` before every release (numbers in
  `docs/EVALUATION.md`).
