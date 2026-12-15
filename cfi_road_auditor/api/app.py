"""FastAPI service: upload a video/photo (+ optional GPS track) -> background audit job -> downloadable reports.

Run:  uvicorn cfi_road_auditor.api.app:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Optional

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from ..config import AuditConfig, CameraDefaults, PerceptionConfig, SamplingConfig
from ..schemas import RoadClass, Terrain

JOBS_DIR = Path(os.environ.get("CFI_JOBS_DIR", "outputs/jobs"))
JOBS_DIR.mkdir(parents=True, exist_ok=True)
STATIC = Path(__file__).parent / "static"
app = FastAPI(title="CFI Road Auditor", version="0.4.0", description="Automated Road Safety Audit for Indian roads (IRC/MoRTH)")
_jobs: Dict[str, Dict] = {}
_lock = threading.Lock()
_executor = ThreadPoolExecutor(max_workers=int(os.environ.get("CFI_WORKERS", "1")))   # audits are CPU-bound: serialise by default
_JOB_RE = re.compile(r"^[0-9a-f]{12}$")
MAX_UPLOAD_BYTES = int(os.environ.get("CFI_MAX_UPLOAD_MB", "2048")) * 1024 * 1024


def _check_job_id(job_id: str) -> None:
    if not _JOB_RE.match(job_id or ""):
        raise HTTPException(404, "job not found")


def _run_job(job_id: str, media: str, track: Optional[str], cfg: AuditConfig, context: Dict):
    from ..pipeline import audit
    with _lock:
        _jobs[job_id]["status"] = "running"; _jobs[job_id]["started"] = time.time()
    try:
        rep = audit(media, cfg, track, context)
        with _lock:
            _jobs[job_id].update(status="done", finished=time.time(), outputs=rep.outputs,
                                 summary=rep.summary.model_dump(), report_id=rep.report_id)
    except Exception as e:  # pragma: no cover
        with _lock:
            _jobs[job_id].update(status="failed", error=str(e), finished=time.time())
    (JOBS_DIR / job_id / "job.json").write_text(json.dumps(_jobs[job_id], default=str, indent=1))


@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text(encoding="utf-8")


@app.post("/api/audits")
def create_audit(background: BackgroundTasks, media: UploadFile = File(...), track: Optional[UploadFile] = File(None),
                       crashes: Optional[UploadFile] = File(None), crash_years: float = Form(3.0),
                       road_class: str = Form("urban_arterial"), terrain: str = Form("plain"), title: str = Form("Road Safety Audit"),
                       location: str = Form(""), design_speed: Optional[float] = Form(None), posted_speed: Optional[float] = Form(None),
                       camera_height: float = Form(1.3), camera_pitch: float = Form(2.0), hfov: float = Form(70.0),
                       interval: float = Form(1.0), max_frames: int = Form(600), segment: float = Form(50.0),
                       use_vlm: bool = Form(False), assumed_speed: Optional[float] = Form(None), height_locked: bool = Form(False),
                       survey_mode: str = Form("drive")):
    try:
        rc, tr = RoadClass(road_class), Terrain(terrain)
    except ValueError as e:
        raise HTTPException(400, str(e))
    job_id = uuid.uuid4().hex[:12]
    jd = JOBS_DIR / job_id; jd.mkdir(parents=True, exist_ok=True)
    mp = jd / ("input" + Path(media.filename or "video.mp4").suffix.lower())
    written = 0
    with open(mp, "wb") as f:
        while True:
            chunk = media.file.read(8 * 1024 * 1024)
            if not chunk:
                break
            written += len(chunk)
            if written > MAX_UPLOAD_BYTES:
                f.close(); shutil.rmtree(jd, ignore_errors=True)
                raise HTTPException(413, f"upload larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
            f.write(chunk)
    if written == 0:
        shutil.rmtree(jd, ignore_errors=True)
        raise HTTPException(400, "empty upload")
    tp = None
    if track is not None and track.filename:
        tp = jd / ("track" + Path(track.filename).suffix.lower())
        with open(tp, "wb") as f:
            shutil.copyfileobj(track.file, f)
    cp = None
    if crashes is not None and crashes.filename:
        cp = jd / "crashes.csv"
        with open(cp, "wb") as f:
            shutil.copyfileobj(crashes.file, f)
    cfg = AuditConfig(survey_mode=survey_mode if survey_mode in ("drive", "walk") else "drive",
                      road_class=rc, terrain=tr, design_speed_kmph=design_speed, posted_speed_kmph=posted_speed,
                      perception=PerceptionConfig(use_vlm=use_vlm),
                      sampling=SamplingConfig(frame_interval_s=interval, max_frames=max_frames, segment_length_m=segment),
                      camera=CameraDefaults(height_m=camera_height, pitch_deg=camera_pitch, hfov_deg=hfov, height_locked=height_locked),
                      out_dir=jd / "report", title=title, verbose=False)
    with _lock:
        _jobs[job_id] = {"job_id": job_id, "status": "queued", "created": time.time(), "media": mp.name, "title": title}
    ctx = {"location": location}
    if assumed_speed is not None:
        ctx["assumed_speed_kmph"] = assumed_speed
    if cp is not None:
        ctx["crashes_path"] = str(cp)
        ctx["crash_period_years"] = crash_years
    _executor.submit(_run_job, job_id, str(mp), str(tp) if tp else None, cfg, ctx)
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/audits/{job_id}")
def get_audit(job_id: str):
    _check_job_id(job_id)
    with _lock:
        j = _jobs.get(job_id)
    if j is None:
        p = JOBS_DIR / job_id / "job.json"
        if not p.exists():
            raise HTTPException(404, "job not found")
        j = json.loads(p.read_text())
    return JSONResponse(json.loads(json.dumps(j, default=str)))


@app.get("/api/audits/{job_id}/report")
def get_report_json(job_id: str):
    _check_job_id(job_id)
    p = JOBS_DIR / job_id / "report" / "audit_report.json"
    if not p.exists():
        raise HTTPException(404, "report not ready")
    return FileResponse(p, media_type="application/json")


_MIME = {"html": "text/html", "pdf": "application/pdf", "json": "application/json", "geojson": "application/geo+json",
         "kml": "application/vnd.google-earth.kml+xml", "dxf": "application/dxf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv": "text/csv"}
_NAME = {"html": "audit_report.html", "pdf": "audit_report.pdf", "json": "audit_report.json", "geojson": "audit_findings.geojson",
         "kml": "audit_findings.kml", "dxf": "audit_strip_plan.dxf", "xlsx": "audit_register.xlsx", "csv": "audit_findings.csv"}


@app.get("/api/audits/{job_id}/download/{kind}")
def download(job_id: str, kind: str):
    _check_job_id(job_id)
    if kind not in _NAME:
        raise HTTPException(400, f"kind must be one of {list(_NAME)}")
    p = JOBS_DIR / job_id / "report" / _NAME[kind]
    if not p.exists():
        raise HTTPException(404, "not available")
    return FileResponse(p, media_type=_MIME[kind], filename=f"{job_id}_{_NAME[kind]}")


@app.get("/api/audits/{job_id}/evidence/{name:path}")
def evidence(job_id: str, name: str):
    _check_job_id(job_id)
    base = (JOBS_DIR / job_id / "report" / "evidence").resolve()
    p = (base / name).resolve()
    if not p.is_relative_to(base) or not p.is_file():
        raise HTTPException(404)
    return FileResponse(p)


# ------------------------------------------------------------------ auditor review
def _report_path(job_id: str) -> Path:
    p = JOBS_DIR / job_id / "report" / "audit_report.json"
    if not p.exists():
        raise HTTPException(404, "report not ready")
    return p


@app.get("/review/{job_id}", response_class=HTMLResponse)
def review_page(job_id: str):
    _check_job_id(job_id)
    return (STATIC / "review.html").read_text(encoding="utf-8")


@app.get("/api/audits/{job_id}/review")
def get_review(job_id: str):
    """Findings with their evidence URLs plus the current review (the saved one, or a fresh template)."""
    from ..review import review_template
    from ..schemas import AuditReport
    _check_job_id(job_id)
    p = _report_path(job_id)
    rep = AuditReport.model_validate_json(p.read_text(encoding="utf-8"))
    saved = JOBS_DIR / job_id / "report" / "review.json"
    review = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else review_template(rep)
    ev_base = (JOBS_DIR / job_id / "report" / "evidence").resolve()
    def ev_url(path: Optional[str]) -> Optional[str]:
        if not path:
            return None
        try:
            rel = Path(path).resolve().relative_to(ev_base)
        except ValueError:
            # report produced elsewhere and copied into the job folder: find the file by name under evidence/
            name = Path(path).name
            for cand in (ev_base / name, ev_base / "frames" / name):
                if cand.is_file():
                    rel = cand.relative_to(ev_base); break
            else:
                return None
        return f"/api/audits/{job_id}/evidence/{rel.as_posix()}"
    findings = []
    for f in rep.findings:
        ev = f.evidence[0] if f.evidence else None
        findings.append({"finding_id": f.finding_id, "rule_id": f.rule_id, "category": f.category, "title": f.title, "observed": f.observed,
                         "chainage_m": f.chainage_m, "side": f.side, "severity": f.severity.value, "likelihood": f.likelihood.value,
                         "risk_score": f.risk_score, "recommendation": f.recommendation, "responsible_agency": f.responsible_agency,
                         "confidence": f.confidence, "standard_ref": f.standard_ref, "review_status": f.review_status, "reviewer_note": f.reviewer_note,
                         "crop_url": ev_url(ev.crop_path) if ev else None, "frame_index": ev.frame_index if ev else None})
    pairs = {g.get("frame_index"): ev_url(g.get("pair_path") or g.get("pair")) for g in rep.gallery if isinstance(g, dict)}
    for fd in findings:
        fd["pair_url"] = pairs.get(fd["frame_index"])
    return {"job_id": job_id, "report_id": rep.report_id, "title": rep.title, "status": rep.status,
            "review_meta": rep.review.model_dump() if rep.review else None, "summary": rep.summary.model_dump(),
            "findings": findings, "review": review, "rules": [{"id": r["id"], "title": r["title"], "category": r["category"]} for r in rules()["rules"]]}


def _run_review(job_id: str, review: Dict):
    from ..review import review_and_write
    with _lock:
        _jobs[job_id]["status"] = "reviewing"
    try:
        rep = review_and_write(str(_report_path(job_id)), review)
        with _lock:
            _jobs[job_id].update(status="done", outputs=rep.outputs, summary=rep.summary.model_dump(), report_id=rep.report_id,
                                 review=rep.review.model_dump() if rep.review else None, finished=time.time())
    except Exception as e:  # pragma: no cover
        with _lock:
            _jobs[job_id].update(status="done", review_error=str(e))
    (JOBS_DIR / job_id / "job.json").write_text(json.dumps(_jobs[job_id], default=str, indent=1))


@app.post("/api/audits/{job_id}/review")
def post_review(job_id: str, review: Dict):
    """Apply an auditor's decisions and regenerate every output. Body = the review JSON (see cfi_road_auditor.review)."""
    from ..review import ReviewError, _validate
    from ..schemas import AuditReport
    _check_job_id(job_id)
    p = _report_path(job_id)
    rep = AuditReport.model_validate_json(p.read_text(encoding="utf-8"))
    try:
        _validate(review, rep)
    except (ReviewError, ValueError) as e:
        raise HTTPException(400, str(e))
    if not str(review.get("reviewer", "")).strip():
        raise HTTPException(400, "reviewer name is required")
    with _lock:
        j = _jobs.get(job_id)
        if j is None:
            jp = JOBS_DIR / job_id / "job.json"
            j = json.loads(jp.read_text()) if jp.exists() else {"job_id": job_id, "status": "done", "created": time.time()}
            _jobs[job_id] = j
        if j.get("status") in ("running", "reviewing", "queued"):
            raise HTTPException(409, f"job is {j['status']}")
        j.pop("review_error", None)
    _executor.submit(_run_review, job_id, review)
    return {"job_id": job_id, "status": "reviewing"}


@app.get("/api/rules")
def rules():
    from ..rules.engine import load_rules
    return load_rules()


@app.get("/api/health")
def health():
    return {"ok": True, "jobs": len(_jobs)}
