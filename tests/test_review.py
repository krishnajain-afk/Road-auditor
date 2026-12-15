"""Auditor review: decisions change the register, the score and the compliance roll-up, and the trail is kept."""
import json

import pytest

from cfi_road_auditor.review import ReviewError, apply_review, load_review, review_template, write_template
from cfi_road_auditor.schemas import (AuditReport, AuditSummary, ComplianceItem, Finding, Likelihood, Priority, RoadClass, RoadModel,
                                      Segment, Severity)
from cfi_road_auditor.scoring.risk import risk_from, summarise


def _finding(fid, rule, cat, ch, sev=Severity.HIGH, lik=Likelihood.PROBABLE):
    score, prio = risk_from(sev, lik)
    return Finding(finding_id=fid, rule_id=rule, category=cat, title=f"{rule} title", description="d", standard_ref="IRC:103-2012 Cl. 6",
                   requirement="r", observed="seen", chainage_m=ch, severity=sev, likelihood=lik, risk_score=score, priority=prio,
                   road_users_affected=["pedestrians"], recommendation="fix", confidence=0.6)


def _report():
    rm = RoadModel(road_class=RoadClass.URBAN_ARTERIAL, length_m=200.0,
                   segments=[Segment(segment_id="S001", start_m=0, end_m=100), Segment(segment_id="S002", start_m=100, end_m=200)])
    fs = [_finding("CFI-RSA-00+010-PED-01", "PED-011", "pedestrian", 10), _finding("CFI-RSA-00+050-PED-02", "PED-011", "pedestrian", 50),
          _finding("CFI-RSA-00+080-DRN-01", "DRN-001", "drainage", 80, Severity.MEDIUM, Likelihood.OCCASIONAL)]
    comp = [ComplianceItem(rule_id="PED-011", category="pedestrian", title="t", standard_ref="s", status="non_compliant", n_findings=2),
            ComplianceItem(rule_id="DRN-001", category="drainage", title="t", standard_ref="s", status="non_compliant", n_findings=1),
            ComplianceItem(rule_id="PED-002", category="pedestrian", title="t", standard_ref="s", status="compliant", n_findings=0)]
    comp += [ComplianceItem(rule_id=f"X-{i:03d}", category="general", title="t", standard_ref="s", status="compliant") for i in range(25)]
    summary = summarise(rm, fs, comp)
    return AuditReport(report_id="CFI-TEST", title="t", generated_at="now", tool_version="0", road_model=rm, findings=fs, compliance=comp, summary=summary)


def test_review_reject_modify_add_rescore_and_trail():
    rep = _report()
    assert rep.status == "draft"
    base = rep.summary.overall_score
    rv = {"reviewer": "A. Auditor", "organisation": "CFI", "note": "desk review",
          "decisions": {"CFI-RSA-00+080-DRN-01": {"status": "rejected", "note": "drain was covered at site visit"},
                        "CFI-RSA-00+010-PED-01": {"status": "modified", "severity": "critical", "likelihood": "frequent", "note": "tripping hazard 60 mm"}},
          "added": [{"rule_id": "PED-002", "chainage_m": 150, "observed": "1.1 m clear width", "note": "taped"},
                    {"title": "Low cable", "chainage_m": 30, "observed": "1.7 m", "severity": "high", "likelihood": "probable"}]}
    out = apply_review(rep, rv)
    assert out.status == "reviewed" and out.review.reviewer == "A. Auditor" and out.review.revision == 1
    assert (out.review.n_accepted, out.review.n_modified, out.review.n_rejected, out.review.n_added) == (1, 1, 1, 2)
    ids = [f.finding_id for f in out.findings]
    assert "CFI-RSA-00+080-DRN-01" not in ids and len(ids) == len(set(ids)) == 4
    assert out.review.rejected[0]["finding_id"] == "CFI-RSA-00+080-DRN-01" and "covered" in out.review.rejected[0]["note"]
    mod = next(f for f in out.findings if f.finding_id == "CFI-RSA-00+010-PED-01")
    assert mod.severity == Severity.CRITICAL and mod.risk_score == 16 and mod.priority == Priority.IMMEDIATE and mod.review_status == "modified"
    added = [f for f in out.findings if f.review_status == "added"]
    assert {f.rule_id for f in added} == {"PED-002", "MAN-001"}
    ped2 = next(f for f in added if f.rule_id == "PED-002")
    assert ped2.title.startswith("Footpath clear width") and "IRC:103" in ped2.standard_ref and ped2.finding_id.startswith("CFI-RSA-00+150-PED-")
    assert next(f for f in added if f.rule_id == "MAN-001").finding_id.startswith("CFI-RSA-00+030-GEN-01")
    comp = {c.rule_id: c for c in out.compliance}
    assert comp["DRN-001"].status == "compliant" and "rejected" in comp["DRN-001"].detail
    assert comp["PED-002"].status == "non_compliant" and comp["PED-002"].n_findings == 1
    assert out.summary.n_findings == 4 and out.summary.overall_score != base
    # the original is untouched
    assert rep.status == "draft" and len(rep.findings) == 3


def test_review_validation_and_templates(tmp_path):
    rep = _report()
    with pytest.raises(ReviewError):
        apply_review(rep, {"decisions": {"NOPE": {"status": "rejected"}}})
    with pytest.raises(ReviewError):
        apply_review(rep, {"decisions": {"CFI-RSA-00+010-PED-01": {"status": "maybe"}}})
    with pytest.raises(ReviewError):
        apply_review(rep, {"decisions": {}, "added": [{"title": "x"}]})
    tpl = review_template(rep)
    assert set(tpl["decisions"]) == {f.finding_id for f in rep.findings} and all(d["status"] == "accepted" for d in tpl["decisions"].values())
    csv_path = write_template(rep, str(tmp_path / "t.csv"))
    text = (tmp_path / "t.csv").read_text()
    text = text.replace("CFI-RSA-00+050-PED-02,50.0,,pedestrian,PED-011 title,seen,high,probable,10,fix,Road owning agency,0.6,,accepted,,,,,",
                        "CFI-RSA-00+050-PED-02,50.0,,pedestrian,PED-011 title,seen,high,probable,10,fix,Road owning agency,0.6,,rejected,duplicate of PED-01,,,,")
    (tmp_path / "t.csv").write_text(text)
    rv = load_review(csv_path)
    assert rv["decisions"]["CFI-RSA-00+050-PED-02"] == {"status": "rejected", "note": "duplicate of PED-01"}
    out = apply_review(rep, {**rv, "reviewer": "B"})
    assert out.review.n_rejected == 1 and len(out.findings) == 2


def test_second_review_bumps_revision():
    rep = _report()
    r1 = apply_review(rep, {"reviewer": "A", "decisions": {}})
    r2 = apply_review(r1, {"reviewer": "A", "decisions": {"CFI-RSA-00+010-PED-01": {"status": "rejected", "note": "x"}}})
    assert r2.review.revision == 2 and len(r2.findings) == 2


def test_api_review_roundtrip(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from cfi_road_auditor.api import app as app_mod
    from cfi_road_auditor.report.builder import write_all_outputs
    monkeypatch.setattr(app_mod, "JOBS_DIR", tmp_path)
    job = "abcdefabcdef"
    rep = _report()
    write_all_outputs(rep, str(tmp_path / job / "report"), pdf=False)
    c = TestClient(app_mod.app)
    r = c.get(f"/api/audits/{job}/review"); assert r.status_code == 200
    body = r.json()
    assert body["status"] == "draft" and len(body["findings"]) == 3 and set(body["review"]["decisions"]) == {f.finding_id for f in rep.findings}
    assert any(x["id"] == "PED-002" for x in body["rules"])
    assert c.get(f"/review/{job}").status_code == 200
    bad = c.post(f"/api/audits/{job}/review", json={"decisions": {"NOPE": {"status": "rejected"}}, "reviewer": "A"})
    assert bad.status_code == 400
    assert c.post(f"/api/audits/{job}/review", json={"decisions": {}}).status_code == 400   # no reviewer
    ok = c.post(f"/api/audits/{job}/review", json={"reviewer": "A. Auditor", "decisions": {"CFI-RSA-00+080-DRN-01": {"status": "rejected", "note": "covered"}}})
    assert ok.status_code == 200
    app_mod._executor.shutdown(wait=True)
    j = json.loads((tmp_path / job / "job.json").read_text())
    assert j["status"] == "done" and j["review"]["n_rejected"] == 1 and j["summary"]["n_findings"] == 2
    rep2 = AuditReport.model_validate_json((tmp_path / job / "report" / "audit_report.json").read_text())
    assert rep2.status == "reviewed" and (tmp_path / job / "report" / "audit_report.draft.json").exists()
    assert "Reviewed register" in (tmp_path / job / "report" / "audit_report.html").read_text()
    assert "review_status" in (tmp_path / job / "report" / "audit_findings.csv").read_text().splitlines()[0]
