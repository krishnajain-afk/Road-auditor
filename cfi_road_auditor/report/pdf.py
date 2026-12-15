"""PDF report (reportlab platypus) mirroring the HTML structure - printable for DRSC / PWD files."""
from __future__ import annotations

import os

from reportlab import rl_config
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..schemas import AuditReport
from ..scoring.risk import PRIORITY_LABEL

_SEV = {"critical": colors.HexColor("#b3261e"), "high": colors.HexColor("#d9480f"), "medium": colors.HexColor("#b58100"),
        "low": colors.HexColor("#2f7d32"), "info": colors.HexColor("#607d8b")}


def _esc(txt) -> str:
    return str(txt).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _p(txt, st):
    """Plain text paragraph (escaped)."""
    return Paragraph(_esc(txt), st)


def _pm(parts, st, sep: str = ""):
    """Paragraph from (text, bold) parts (inline by default, `sep="<br/>"` for one per line); text is escaped, markup is ours."""
    html = sep.join(f"<b>{_esc(t)}</b>" if b else _esc(t) for t, b in parts)
    return Paragraph(html, st)



rl_config.useA85 = 0

_FONT = {"regular": "Helvetica", "bold": "Helvetica-Bold"}


def _register_fonts() -> None:
    """Helvetica (the reportlab default) has no glyphs for >=, the rupee sign, degree, multiplication or Indian names with
    diacritics; they print as black boxes. DejaVu Sans covers them and ships with matplotlib, which the auditor already
    depends on. Devanagari needs complex-text shaping that reportlab does not do: Hindi text stays in the HTML report."""
    if _FONT["regular"] != "Helvetica":
        return
    candidates = [os.environ.get("CFI_PDF_FONT_DIR", "")]
    try:
        import matplotlib
        candidates.append(os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf"))
    except Exception:
        pass
    candidates += ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/Library/Fonts", "C:/Windows/Fonts"]
    for d in candidates:
        reg, bold = os.path.join(d, "DejaVuSans.ttf"), os.path.join(d, "DejaVuSans-Bold.ttf")
        if d and os.path.exists(reg) and os.path.exists(bold):
            try:
                from reportlab.pdfbase import pdfmetrics
                from reportlab.pdfbase.ttfonts import TTFont
                from reportlab.lib.fonts import addMapping
                pdfmetrics.registerFont(TTFont("CFISans", reg)); pdfmetrics.registerFont(TTFont("CFISans-Bold", bold))
                addMapping("CFISans", 0, 0, "CFISans"); addMapping("CFISans", 1, 0, "CFISans-Bold")
                addMapping("CFISans", 0, 1, "CFISans"); addMapping("CFISans", 1, 1, "CFISans-Bold")
                _FONT.update(regular="CFISans", bold="CFISans-Bold")
                return
            except Exception:   # pragma: no cover - fall back to Helvetica
                continue


def _pdf_sized(path: str, max_w: int = 1100, quality: int = 72) -> str:
    """A print-sized copy of a large evidence image (the PDF embeds JPEGs as-is; 16 full-size pairs made a 13 MB file)."""
    try:
        import cv2
        img = cv2.imread(path)
        if img is None or img.shape[1] <= max_w:
            return path
        out = os.path.join(os.path.dirname(path), "_pdf_" + os.path.basename(path))
        if not os.path.exists(out):
            h = int(img.shape[0] * max_w / img.shape[1])
            cv2.imwrite(out, cv2.resize(img, (max_w, h), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, quality])
        return out
    except Exception:
        return path

def write_pdf(report: AuditReport, path: str) -> str:
    _register_fonts()
    ss = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=ss["BodyText"], fontSize=7.5, leading=9.5, alignment=TA_LEFT, fontName=_FONT["regular"])
    body = ParagraphStyle("body", parent=ss["BodyText"], fontSize=9, leading=12, fontName=_FONT["regular"])
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontName=_FONT["bold"])
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName=_FONT["bold"])
    h3 = ParagraphStyle("h3", parent=ss["Heading3"], fontName=_FONT["bold"])
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title=report.title, author="CFI Road Auditor")
    rm, s = report.road_model, report.summary
    el = [_p(report.title, h1), _p(f"Report {report.report_id} | {report.generated_at} | CFI Road Auditor v{report.tool_version} | Stage-5 RSA per IRC:SP:88-2019", small), Spacer(1, 6)]
    if report.status == "reviewed" and report.review:
        rv = report.review
        el.append(_pm([(f"Reviewed register (revision {rv.revision}). ", True),
                       (f"Signed off by {rv.reviewer}" + (f", {rv.organisation}" if rv.organisation else "") +
                        f" on {rv.date}: {rv.n_accepted} accepted, {rv.n_modified} modified, {rv.n_rejected} rejected, {rv.n_added} added on site." +
                        (f" {rv.note}" if rv.note else ""), False)], body))
    else:
        el.append(_pm([("DRAFT - automated screening, not yet reviewed. ", True),
                       ("A certified Road Safety Auditor must accept, modify or reject each finding (IRC:SP:88-2019 Cl. 2.4) before this register "
                        "is issued to the road owning agency.", False)], body))
    el.append(Spacer(1, 4))
    el.append(_p("1. Executive summary", h2))
    if s.rated:
        kp = [["Safety score", f"{s.overall_score}/100"], ["Indicative star band", "*" * s.star_rating + f" ({s.star_rating}/5, not an official iRAP rating)"]]
    else:
        kp = [["Safety score", "not rated"], ["Why", s.rating_note]]
    kp += [
          ["Findings", f"{s.n_findings} (critical {s.n_by_severity.get('critical', 0)}, high {s.n_by_severity.get('high', 0)}, medium {s.n_by_severity.get('medium', 0)}, low {s.n_by_severity.get('low', 0)})"],
          ["Surveyed length", f"{s.length_m:.0f} m"], ["Road class / design speed", f"{rm.road_class.value} / {rm.design_speed_kmph} km/h"],
          ["Checklist coverage", f"{s.coverage_pct}% ({s.assessed_rules} assessed, {s.not_assessed_rules} not assessable from media)"]]
    t = Table([[_p(a, body), _p(b, body)] for a, b in kp], colWidths=[55 * mm, 120 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f3f5f8"))]))
    el += [t, Spacer(1, 6), _p("Top risks", h3)]
    for x in s.top_risks:
        el.append(_p("- " + x, body))
    if report.outputs.get("strip") and os.path.exists(report.outputs["strip"]):
        try:
            el += [Spacer(1, 6), _p("Where the findings are (chainage strip: rows = categories, colour = severity, size = risk)", h3),
                   Image(report.outputs["strip"], width=180 * mm, height=90 * mm, kind="proportional")]
        except Exception:
            pass
    el += [_p("2. Methodology and limitations", h2)]
    for k, v in report.methodology.items():
        el.append(Paragraph(f"<b>{_esc(k)}</b>: {_esc(v if not isinstance(v, list) else '; '.join(map(str, v)))}", body))
    for l in report.limitations:
        el.append(_p("- " + l, small))
    el += [PageBreak(), _p(f"3. Findings register ({len(report.findings)})", h2)]
    rows = [[_p(x, small) for x in ("ID", "Ch. (m)", "Finding / observed", "Standard", "Sev.", "Risk", "Priority")]]
    for f in report.findings:
        rows.append([_p(f.finding_id, small), _p(f"{f.chainage_m:.0f}" + (f"-{f.chainage_end_m:.0f}" if f.chainage_end_m else ""), small),
                     _pm([(f.title, True), (f.observed, False)], small), _p(f.standard_ref, small), _p(f.severity.value, small), _p(f.risk_score, small),
                     _p(PRIORITY_LABEL[f.priority].split(" - ")[0], small)])
    t = Table(rows, colWidths=[27 * mm, 14 * mm, 62 * mm, 40 * mm, 13 * mm, 9 * mm, 20 * mm], repeatRows=1)
    st = [("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9edf2")), ("VALIGN", (0, 0), (-1, -1), "TOP")]
    for i, f in enumerate(report.findings, 1):
        st.append(("TEXTCOLOR", (4, i), (4, i), _SEV[f.severity.value]))
    t.setStyle(TableStyle(st)); el.append(t)
    if report.gallery:
        el += [PageBreak(), _p(f"3b. Annotated evidence walk-through ({min(len(report.gallery), 16)} of {len(report.gallery)} frames)", h2),
               _p("Left: the survey frame as recorded. Right: every finding boxed and numbered to match the legend and the register IDs; thin blue boxes are reference assets, not findings.", small)]
        for g in report.gallery[:16]:
            if g.get("pair") and os.path.exists(g["pair"]):
                try:
                    el.append(_p(f"Frame {g['frame_index']} - Ch. {g['chainage_m']:.0f} m - " + "; ".join(f"{it['n']} {it['finding_id']}" for it in g["items"][:6]), small))
                    el.append(Image(_pdf_sized(g["pair"]), width=180 * mm, height=110 * mm, kind="proportional"))
                    el.append(Spacer(1, 6))
                except Exception:
                    pass
    el += [PageBreak(), _p("4. Finding sheets", h2)]
    for f in report.findings:
        el.append(Paragraph(f"<b>{_esc(f.finding_id)} - {_esc(f.title)}</b> [{f.severity.value.upper()}, risk {f.risk_score}] Ch. {f.chainage_m:.0f} m" + (f" ({f.geo.lat:.6f}, {f.geo.lon:.6f})" if f.geo else ""), body))
        rows = [[_p("Standard", small), _p(f.standard_ref, small)], [_p("Requirement", small), _p(f.requirement, small)], [_p("Observed", small), _p(f.observed, small)],
                [_p("Recommendation", small), _p(f.recommendation, small)], [_p("Agency / priority", small), _p(f"{f.responsible_agency} / {PRIORITY_LABEL[f.priority]}", small)],
                [_p("Confidence / tags", small), _p(f"{f.confidence:.0%} / {', '.join(f.tags)}", small)]]
        if f.review_status != "auto":
            rows.append([_p("Auditor review", small), _p(f"{f.review_status}" + (f" - {f.reviewer_note}" if f.reviewer_note else ""), small)])
        t = Table(rows, colWidths=[32 * mm, 148 * mm]); t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        el.append(t)
        if f.evidence and f.evidence[0].crop_path and os.path.exists(f.evidence[0].crop_path):
            try:
                el.append(Image(_pdf_sized(f.evidence[0].crop_path, max_w=900), width=120 * mm, height=68 * mm, kind="proportional"))
            except Exception:
                pass
        el.append(Spacer(1, 8))
    el += [PageBreak(), _p("5. Compliance matrix", h2)]
    rows = [[_p(x, small) for x in ("Rule", "Check", "Standard", "Status", "Detail")]]
    for c in report.compliance:
        rows.append([_p(c.rule_id, small), _p(c.title, small), _p(c.standard_ref, small), _p(c.status, small), _p(c.detail, small)])
    t = Table(rows, colWidths=[16 * mm, 55 * mm, 60 * mm, 20 * mm, 34 * mm], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9edf2")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    el.append(t)
    if report.checklist:
        el += [PageBreak(), _p("6. IRC:SP:88-2019 Stage-5 checklist", h2)]
        rows = [[_p(x, small) for x in ("#", "Section", "Question", "Status", "Findings")]]
        for c in report.checklist:
            rows.append([_p(c.n, small), _p(f"{c.section} {c.section_title}", small), _p(c.question, small), _p(c.status.replace("_", " "), small), _p(c.n_findings or "", small)])
        t = Table(rows, colWidths=[8 * mm, 32 * mm, 100 * mm, 25 * mm, 15 * mm], repeatRows=1)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9edf2")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        el.append(t)
    el += [Spacer(1, 10), _p("This automated audit supports and does not replace a certified Road Safety Auditor (IRC:SP:88-2019). Items tagged needs_field_verification must be confirmed on site.", small)]
    doc.build(el)
    return path
