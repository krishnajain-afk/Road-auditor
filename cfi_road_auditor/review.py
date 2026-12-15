"""Auditor review: accept / modify / reject the automated findings, add site observations, re-score, regenerate.

The automated register is a DRAFT. A certified auditor (IRC:SP:88-2019 Cl. 2.4) goes through it with the evidence,
decides each line, and the reviewed register is what goes to the road owning agency. This module keeps that decision
trail: rejected findings stay listed in the report's review block, modified ones carry the reviewer's note, and the
compliance matrix, checklist roll-up and score are recomputed from what the auditor kept.

Review file (JSON):
    {"reviewer": "A. Sharma", "organisation": "CFI", "date": "2026-12-15", "note": "site visit 14 Dec",
     "decisions": {"CFI-RSA-00+065-PED-11": {"status": "accepted"},
                   "CFI-RSA-00+012-PED-04": {"status": "rejected", "note": "temporary - vendor had moved by site visit"},
                   "CFI-RSA-00+023-PAV-02": {"status": "modified", "severity": "high", "note": "0.5 m deep, kerb-side"}},
     "added": [{"rule_id": "PED-002", "chainage_m": 140, "observed": "1.1 m clear width behind the transformer",
                "severity": "high", "note": "measured on site"}]}

The same decisions can come from the CSV template (`review_template(..., fmt="csv")`), which auditors fill in Excel:
one row per finding with a `decision` column (accepted / modified / rejected) and optional overrides.
"""
from __future__ import annotations

import copy
import csv
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from .rules.engine import CATEGORY_CODE, evaluate_checklist, load_rules
from .schemas import AuditReport, ComplianceItem, Evidence, Finding, GeoPoint, Likelihood, Priority, ReviewMeta, Severity
from .scoring.risk import risk_from, summarise

DECISIONS = {"accepted", "modified", "rejected"}
OVERRIDABLE = ("severity", "likelihood", "recommendation", "responsible_agency", "observed", "title", "chainage_m", "side")
TEMPLATE_COLS = ["finding_id", "chainage_m", "side", "category", "title", "observed", "severity", "likelihood", "risk_score",
                 "recommendation", "responsible_agency", "confidence", "evidence", "decision", "note",
                 "new_severity", "new_likelihood", "new_recommendation", "new_agency"]


class ReviewError(ValueError):
    pass


# ------------------------------------------------------------------------------------------------ template
def review_template(report: AuditReport) -> Dict[str, Any]:
    """Every finding pre-filled as 'accepted' so the auditor only has to change what they disagree with."""
    return {
        "report_id": report.report_id, "reviewer": "", "organisation": "", "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "note": "",
        "decisions": {f.finding_id: {"status": "accepted", "note": ""} for f in report.findings},
        "added": [],
    }


def write_template(report: AuditReport, path: str) -> str:
    if path.lower().endswith(".csv"):
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh); w.writerow(TEMPLATE_COLS)
            for f in report.findings:
                ev = (f.evidence[0].crop_path or f.evidence[0].frame_path or "") if f.evidence else ""
                w.writerow([f.finding_id, round(f.chainage_m, 1), f.side or "", f.category, f.title, f.observed, f.severity.value,
                            f.likelihood.value, f.risk_score, f.recommendation, f.responsible_agency, round(f.confidence, 2), ev,
                            "accepted", "", "", "", "", ""])
        return path
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(review_template(report), fh, indent=1, ensure_ascii=False)
    return path


def load_review(path: str) -> Dict[str, Any]:
    """JSON review, or the CSV template filled in. CSV cannot carry 'added' findings or the reviewer name (pass those
    on the command line)."""
    if path.lower().endswith(".csv"):
        decisions: Dict[str, Dict] = {}
        with open(path, newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                fid = (row.get("finding_id") or "").strip()
                if not fid:
                    continue
                d: Dict[str, Any] = {"status": (row.get("decision") or "accepted").strip().lower() or "accepted", "note": (row.get("note") or "").strip()}
                for col, key in (("new_severity", "severity"), ("new_likelihood", "likelihood"), ("new_recommendation", "recommendation"), ("new_agency", "responsible_agency")):
                    v = (row.get(col) or "").strip()
                    if v:
                        d[key] = v
                if d["status"] == "accepted" and any(k in d for k in OVERRIDABLE):
                    d["status"] = "modified"
                decisions[fid] = d
        return {"decisions": decisions, "added": []}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ------------------------------------------------------------------------------------------------ apply
def _validate(review: Dict[str, Any], report: AuditReport) -> None:
    if not isinstance(review.get("decisions", {}), dict):
        raise ReviewError("'decisions' must be an object keyed by finding_id")
    known = {f.finding_id for f in report.findings}
    for fid, d in review.get("decisions", {}).items():
        if fid not in known:
            raise ReviewError(f"unknown finding_id {fid!r}")
        st = str(d.get("status", "accepted")).lower()
        if st not in DECISIONS:
            raise ReviewError(f"{fid}: status must be one of {sorted(DECISIONS)}, got {st!r}")
        if "severity" in d:
            Severity(str(d["severity"]).lower())
        if "likelihood" in d:
            Likelihood(str(d["likelihood"]).lower())
    for i, a in enumerate(review.get("added", []) or []):
        if "chainage_m" not in a:
            raise ReviewError(f"added[{i}]: chainage_m is required")
        if not (a.get("rule_id") or a.get("title")):
            raise ReviewError(f"added[{i}]: give a rule_id from the catalogue or a title")


def _added_finding(a: Dict[str, Any], rules_by_id: Dict[str, Dict], report: AuditReport) -> Finding:
    rule = rules_by_id.get(str(a.get("rule_id", "")).upper())
    sev = Severity(str(a.get("severity") or (rule or {}).get("severity", "medium")).lower())
    lik = Likelihood(str(a.get("likelihood") or (rule or {}).get("likelihood", "occasional")).lower())
    score, prio = risk_from(sev, lik)
    ch = float(a["chainage_m"])
    geo = None
    if a.get("lat") is not None and a.get("lon") is not None:
        geo = GeoPoint(lat=float(a["lat"]), lon=float(a["lon"]), t=0.0)
    else:   # borrow the position of the nearest frame on the walk
        near = min((f for f in report.road_model.frames if f.chainage_m is not None and f.geo), key=lambda f: abs(f.chainage_m - ch), default=None)
        geo = near.geo if near else None
    ev: List[Evidence] = []
    if a.get("photo"):
        ev.append(Evidence(frame_path=str(a["photo"]), note="auditor's site photo"))
    return Finding(
        finding_id="PENDING", rule_id=(rule or {}).get("id", "MAN-001"), category=(rule or {}).get("category", a.get("category", "general")),
        title=str(a.get("title") or rule["title"]), description=str((rule or {}).get("requirement", a.get("requirement", "Auditor observation"))),
        standard_ref=str(a.get("standard_ref") or (rule or {}).get("standard_ref", "Auditor's professional judgement (IRC:SP:88-2019 Cl. 2.4)")),
        requirement=str((rule or {}).get("requirement", a.get("requirement", ""))), observed=str(a.get("observed", "")),
        chainage_m=ch, chainage_end_m=(float(a["chainage_end_m"]) if a.get("chainage_end_m") is not None else None), geo=geo,
        side=a.get("side"), severity=sev, likelihood=lik, risk_score=score, priority=prio,
        road_users_affected=list(a.get("users") or (rule or {}).get("users", ["pedestrians"])),
        recommendation=str(a.get("recommendation") or (rule or {}).get("recommendation", "")),
        responsible_agency=str(a.get("responsible_agency") or (rule or {}).get("agency", "Road owning agency")),
        confidence=1.0, evidence=ev, tags=["auditor_added"], review_status="added", reviewer_note=str(a.get("note", "")),
    )


def _renumber_added(findings: List[Finding]) -> None:
    """Added findings get ids in the same CFI-RSA-<km>+<mmm>-<CAT>-<nn> scheme, numbered after the automated ones."""
    used: Dict[str, int] = defaultdict(int)
    for f in findings:
        if f.review_status != "added":
            code = f.finding_id.split("-")[-2] if f.finding_id.count("-") >= 4 else "GEN"
            used[code] = max(used[code], int(f.finding_id.split("-")[-1]) if f.finding_id.split("-")[-1].isdigit() else 0)
    for f in sorted((f for f in findings if f.review_status == "added"), key=lambda f: f.chainage_m):
        code = CATEGORY_CODE.get(f.category, "GEN")
        used[code] += 1
        km = int(f.chainage_m // 1000); m = int(f.chainage_m % 1000)
        f.finding_id = f"CFI-RSA-{km:02d}+{m:03d}-{code}-{used[code]:02d}"


def apply_review(report: AuditReport, review: Dict[str, Any]) -> AuditReport:
    """Return a new AuditReport with the auditor's decisions applied and the scores recomputed."""
    _validate(review, report)
    rep = copy.deepcopy(report)
    decisions = {k: dict(v) for k, v in (review.get("decisions") or {}).items()}
    kept: List[Finding] = []
    rejected: List[Dict[str, Any]] = []
    counts = Counter()
    for f in rep.findings:
        d = decisions.get(f.finding_id, {"status": "accepted"})
        st = str(d.get("status", "accepted")).lower()
        note = str(d.get("note", "") or "")
        if st == "rejected":
            rejected.append({"finding_id": f.finding_id, "rule_id": f.rule_id, "title": f.title, "chainage_m": f.chainage_m, "note": note})
            counts["rejected"] += 1
            continue
        if st == "modified":
            for k in OVERRIDABLE:
                if k in d and d[k] not in (None, ""):
                    if k == "severity":
                        f.severity = Severity(str(d[k]).lower())
                    elif k == "likelihood":
                        f.likelihood = Likelihood(str(d[k]).lower())
                    elif k == "chainage_m":
                        f.chainage_m = float(d[k])
                    else:
                        setattr(f, k, str(d[k]))
            f.risk_score, f.priority = risk_from(f.severity, f.likelihood)
            f.confidence = 1.0
            counts["modified"] += 1
        else:
            counts["accepted"] += 1
        f.review_status = st
        f.reviewer_note = note
        kept.append(f)
    rules_by_id = {r["id"]: r for r in load_rules()["rules"]}
    for a in review.get("added", []) or []:
        kept.append(_added_finding(a, rules_by_id, rep))
        counts["added"] += 1
    _renumber_added(kept)
    kept.sort(key=lambda f: (-f.risk_score, f.chainage_m))
    rep.findings = kept
    # compliance: a rule whose automated findings were all rejected is compliant on review; added findings make a rule non-compliant
    n_by_rule = Counter(f.rule_id for f in kept)
    rejected_rules = Counter(r["rule_id"] for r in rejected)
    comp: List[ComplianceItem] = []
    seen = set()
    for c in rep.compliance:
        seen.add(c.rule_id)
        n = n_by_rule.get(c.rule_id, 0)
        if c.status == "non_compliant" and n == 0 and rejected_rules.get(c.rule_id):
            c = c.model_copy(update={"status": "compliant", "n_findings": 0, "detail": f"{rejected_rules[c.rule_id]} automated finding(s) rejected on auditor review"})
        elif n and c.status != "non_compliant":
            c = c.model_copy(update={"status": "non_compliant", "n_findings": n, "detail": "added by the auditor on review"})
        elif c.status == "non_compliant":
            c = c.model_copy(update={"n_findings": n})
        comp.append(c)
    for rid, n in n_by_rule.items():
        if rid not in seen:
            f0 = next(f for f in kept if f.rule_id == rid)
            comp.append(ComplianceItem(rule_id=rid, category=f0.category, title=f0.title, standard_ref=f0.standard_ref,
                                       status="non_compliant", detail="added by the auditor on review", n_findings=n))
    rep.compliance = comp
    rep.checklist = evaluate_checklist(comp)
    rep.summary = summarise(rep.road_model, kept, comp)
    rep.summary.checklist_counts = dict(Counter(c.status for c in rep.checklist))
    prev = report.review.revision if report.review else 0
    rep.review = ReviewMeta(reviewer=str(review.get("reviewer") or "unnamed auditor"), organisation=str(review.get("organisation", "")),
                            date=str(review.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")), revision=prev + 1,
                            n_accepted=counts["accepted"], n_modified=counts["modified"], n_rejected=counts["rejected"], n_added=counts["added"],
                            rejected=rejected, note=str(review.get("note", "")))
    rep.status = "reviewed"
    rep.generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return rep


def review_and_write(report_json: str, review: Dict[str, Any], out_dir: Optional[str] = None, pdf: bool = True) -> AuditReport:
    """Load a written report, apply the review, keep the automated draft next to it, regenerate every output."""
    from .report.builder import write_all_outputs
    with open(report_json, encoding="utf-8") as fh:
        report = AuditReport.model_validate_json(fh.read())
    src_dir = os.path.dirname(os.path.abspath(report_json))
    out_dir = out_dir or src_dir
    os.makedirs(out_dir, exist_ok=True)
    draft = os.path.join(out_dir, "audit_report.draft.json")
    if report.status == "draft" and not os.path.exists(draft):
        with open(draft, "w", encoding="utf-8") as fh:
            fh.write(report.model_dump_json(indent=2))
    rep = apply_review(report, review)
    with open(os.path.join(out_dir, "review.json"), "w", encoding="utf-8") as fh:
        json.dump(review, fh, indent=1, ensure_ascii=False)
    seglen = 50.0
    if rep.road_model.segments:
        s0 = rep.road_model.segments[0]
        seglen = float(s0.end_m - s0.start_m) or 50.0
    write_all_outputs(rep, out_dir, seglen, pdf=pdf)
    return rep


def main(argv: Optional[Sequence[str]] = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="cfi-review", description="Auditor review of a CFI Road Auditor register")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("template", help="write a review template (CSV for Excel, or JSON) with every finding pre-accepted")
    t.add_argument("report_json"); t.add_argument("--out", default="review_template.csv")
    a = sub.add_parser("apply", help="apply a filled review and regenerate the reports")
    a.add_argument("report_json"); a.add_argument("review", help="review .json or the filled .csv template")
    a.add_argument("--out", help="output directory (default: next to the report)")
    a.add_argument("--reviewer", default=""); a.add_argument("--organisation", default=""); a.add_argument("--note", default="")
    a.add_argument("--no-pdf", action="store_true")
    ns = ap.parse_args(argv)
    if ns.cmd == "template":
        with open(ns.report_json, encoding="utf-8") as fh:
            rep = AuditReport.model_validate_json(fh.read())
        print(write_template(rep, ns.out)); return 0
    review = load_review(ns.review)
    for k in ("reviewer", "organisation", "note"):
        if getattr(ns, k):
            review[k] = getattr(ns, k)
    rep = review_and_write(ns.report_json, review, ns.out, pdf=not ns.no_pdf)
    r = rep.review
    print(f"reviewed by {r.reviewer}: {r.n_accepted} accepted, {r.n_modified} modified, {r.n_rejected} rejected, {r.n_added} added; "
          f"{len(rep.findings)} findings, score {rep.summary.overall_score}; outputs: {', '.join(sorted(k for k in rep.outputs if not k.endswith('_error')))}")
    return 0


if __name__ == "__main__":   # pragma: no cover
    raise SystemExit(main())
