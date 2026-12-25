"""Right to Walk section for one road (both sides).

Usage:
  python -m cfi_road_auditor.rtw --config road.json --out <dir>

road.json:
  {"road": "Sector 46/47 dividing road", "slug": "s4647", "area": "Sector 46/47", "owner": "gmda", "date": "2026-12-20",
   "speed_mps": 1.25, "segment_m": 100, "clip_speed_mps": {"<clip>": 0.3},
   "road_questions": {"divider": true, "lanes": 3, "through": true, "gates": false},
   "reviews_dir": ".../rtw_reviews", "frames_root": ".../pass1",
   "sides": {"Right": ["IMG_0837", "IMG_0830", "IMG_0829"], "Left": ["IMG_0835"]}}
Writes rtw.json, rtw_checks.json (Right to Walk dataset rows), rtw_register.xlsx, rtw_summary.md and rtw_section.html.
"""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

from .engine import BAND_NAME, evaluate_side, items, kinds_by_id, load_reviews, load_spec, road_class, to_dataset_rows

ANS = {"yes": "Yes", "partly": "Partly", "no": "No", "cant": "Can't tell", None: "–"}


def run(cfg: dict) -> dict:
    rq = cfg.get("road_questions", {})
    cfg["road_class"] = road_class(rq.get("divider"), rq.get("lanes"), rq.get("through"), rq.get("gates"))
    speed = float(cfg.get("speed_mps", 1.25))
    out = {"road": cfg["road"], "owner": cfg.get("owner", "unknown"), "date": cfg.get("date"), "road_class": cfg["road_class"],
           "method": "Right to Walk footpath check v1.3, scored from a video review (CFI Road Auditor)", "sides": {}}
    for side, clips in cfg["sides"].items():
        counts = {c: len(list((Path(cfg["frames_root"]) / c / "frames").glob("frame_*.jpg"))) for c in clips}
        cs = cfg.get("clip_speed_mps", {})
        frames = load_reviews(Path(cfg["reviews_dir"]), clips, counts, speed, cs)
        length = sum(n * cs.get(c, speed) for c, n in counts.items())
        res = evaluate_side(frames, side, float(cfg.get("segment_m", 100)), length_m=length)
        res["clips"] = clips
        out["sides"][side] = res
    out["rows"] = [r for s in out["sides"].values() for r in to_dataset_rows(cfg, s)]
    return out


def write(res: dict, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    rows = res.pop("rows")
    (out_dir / "rtw.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    (out_dir / "rtw_checks.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    paths["json"], paths["rows"] = str(out_dir / "rtw.json"), str(out_dir / "rtw_checks.json")
    paths["md"] = str(_md(res, out_dir / "rtw_summary.md"))
    paths["html"] = str(_html(res, out_dir / "rtw_section.html"))
    try:
        paths["xlsx"] = str(_xlsx(res, rows, out_dir / "rtw_register.xlsx"))
    except ImportError:
        pass
    res["rows"] = rows
    return paths


def _md(res: dict, p: Path) -> Path:
    kb = kinds_by_id()
    L = [f"# Right to Walk: {res['road']}", "", f"Owner: {res['owner'].upper()} · road class: {res['road_class'] or 'not set'} · "
         f"survey {res.get('date') or ''} · {res['method']}", ""]
    for side, s in res["sides"].items():
        sm = s["summary"]
        L += [f"## {side} side ({s['length_m']} m, clips {', '.join(s['clips'])})", "",
              f"- 100 m checks: {sm.get('checks', 0)}; mean score {sm.get('mean_score')} (range {sm.get('min_score')}–{sm.get('max_score')})",
              f"- Bands: " + ", ".join(f"{BAND_NAME[b]} {n}" for b, n in sorted(sm.get('bands', {}).items())),
              f"- 100 m test passed: {sm.get('gate_pass', 0)} of {sm.get('gate_tested', 0)}",
              f"- Obstructions counted: {sm.get('kinds_total', 0)} (" + ", ".join(f"{kb[k]['name_en']} {n}" for k, n in sm.get('kinds', {}).items()) + ")",
              "", "| Check | Chainage | 100 m test | Score | Band | Obstructions | Main shortfalls |", "|---|---|---|---|---|---|---|"]
        for c in s["segments"]:
            L.append(f"| {c['check_id']} | {c['from_m']}–{c['to_m']} m | {ANS[c['answers'].get('gate')]} | {c['score']} | {c['band_name'] or '–'} | "
                     + (", ".join(f"{k}×{n}" for k, n in c['obs'].items()) or "none") + " | "
                     + ", ".join(f"{f['label']} ({f['answer']})" for f in c['fails'][:3]) + " |")
        L.append("")
    p.write_text("\n".join(L))
    return p


def _html(res: dict, p: Path) -> Path:
    kb = kinds_by_id()
    e = html.escape
    band_col = {"g": "#1d7a46", "a": "#b26a00", "r": "#b42318", None: "#666"}
    parts = [f"<section class='rtw'><h2>Right to Walk: {e(res['road'])}</h2>",
             f"<p class='meta'>Owner {e(res['owner'].upper())} · road class {e(res['road_class'] or 'not set')} · {e(res.get('date') or '')}. "
             f"{e(res['method'])}. Scores are the project's measure, not a legal compliance finding.</p>"]
    for side, s in res["sides"].items():
        sm = s["summary"]
        parts.append(f"<h3>{e(side)} side · {s['length_m']} m · {sm.get('checks', 0)} checks</h3>")
        parts.append(f"<p>Mean score <b>{sm.get('mean_score')}</b> · 100 m test passed {sm.get('gate_pass', 0)} of {sm.get('gate_tested', 0)} · "
                     f"{sm.get('kinds_total', 0)} obstructions counted</p>")
        parts.append("<table><tr><th>Check</th><th>Chainage</th><th>100 m test</th>" +
                     "".join(f"<th title='{e(q['question_en'])}'>{e(q['label_en'])} ({q['weight']})</th>" for q in items()) +
                     "<th>Score</th><th>Band</th><th>Obstructions</th></tr>")
        for c in s["segments"]:
            a = c["answers"]
            cells = "".join(f"<td class='{a.get(q['id']) or 'na'}'{(' title=' + chr(39) + e(c['auto'][q['id']]) + chr(39)) if q['id'] in c['auto'] else ''}>"
                            f"{ANS[a.get(q['id'])]}{'*' if q['id'] in c['auto'] else ''}</td>" for q in items())
            parts.append(f"<tr><td>{c['check_id']}</td><td>{c['from_m']}–{c['to_m']} m</td><td class='{a.get('gate') or 'na'}'>{ANS[a.get('gate')]}</td>{cells}"
                         f"<td><b>{c['score']}</b></td><td style='color:{band_col[c['band']]}'>{e(c['band_name'] or '–')}</td>"
                         f"<td>{e(', '.join(kb[k]['name_en'] + (' ×' + str(n) if n > 1 else '') for k, n in c['obs'].items()) or 'none')}</td></tr>")
        parts.append("</table>")
    parts.append("<p class='note'>* inferred from the video, not answered on the spot (hover for the reason).</p></section>")
    css = ("body{font-family:system-ui,sans-serif;margin:24px;color:#1b1b1f}table{border-collapse:collapse;font-size:12px;margin:8px 0 20px}"
           "td,th{border:1px solid #ddd;padding:4px 6px;text-align:center}th{background:#f3f3f6}td.yes{background:#e6f4ea}td.partly{background:#fff4e0}"
           "td.no{background:#fde7e7}td.cant,td.na{color:#888}.meta,.note{color:#555;font-size:13px}")
    p.write_text(f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Right to Walk: {e(res['road'])}</title><style>{css}</style></head>"
                 f"<body>{''.join(parts)}</body></html>")
    return p


def _xlsx(res: dict, rows: list, p: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    kb = kinds_by_id()
    wb = Workbook()
    ws = wb.active
    ws.title = "100 m checks"
    hdr = ["Side", "Check", "From m", "To m", "Clips", "100 m test"] + [f"{q['label_en']} ({q['weight']})" for q in items()] + \
          ["Score", "Band", "Obstructions", "Inferred answers", "First frame", "Last frame", "Frames usable"]
    ws.append(hdr)
    fill = {"yes": "E6F4EA", "partly": "FFF4E0", "no": "FDE7E7"}
    for side, s in res["sides"].items():
        for c in s["segments"]:
            a = c["answers"]
            ws.append([side, c["check_id"], c["from_m"], c["to_m"], " ".join(c["clips"]), ANS[a.get("gate")]] +
                      [ANS[a.get(q["id"])] for q in items()] +
                      [c["score"], c["band_name"], ", ".join(f"{k}×{n}" for k, n in c["obs"].items()),
                       "; ".join(f"{k}: {v}" for k, v in c["auto"].items()), c["first_frame"], c["last_frame"], c["frames_usable"]])
            r = ws.max_row
            for j, q in enumerate(["gate"] + [q["id"] for q in items()]):
                v = a.get(q)
                if v in fill:
                    ws.cell(r, 6 + j).fill = PatternFill("solid", fgColor=fill[v])
    for c in ws[1]:
        c.font = Font(bold=True)
    ws2 = wb.create_sheet("Obstructions")
    ws2.append(["Side", "Kind", "Name", "Effect", "Count", "Per 100 m", "Who must fix", "Fix", "Rule"])
    for side, s in res["sides"].items():
        for k, n in s["summary"].get("kinds", {}).items():
            ws2.append([side, k, kb[k]["name_en"], kb[k]["effect"], n, s["summary"]["kinds_per_100m"].get(k), kb[k]["who_must_fix"], kb[k]["fix"], kb[k]["rule"]])
    for c in ws2[1]:
        c.font = Font(bold=True)
    ws3 = wb.create_sheet("Dataset rows")
    keys = ["id", "side", "road", "owner", "road_class", "gate", "score", "band", "length_m", "chainage_from_m", "chainage_to_m", "status", "method"]
    ws3.append(keys + ["obs", "answers"])
    for r in rows:
        ws3.append([r.get(k) for k in keys] + [json.dumps(r["obs"]), json.dumps(r["answers"])])
    wb.save(p)
    return p


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    res = run(cfg)
    paths = write(res, Path(a.out))
    for side, s in res["sides"].items():
        sm = s["summary"]
        print(f"{side}: {s['length_m']} m, {sm.get('checks', 0)} checks, mean score {sm.get('mean_score')}, "
              f"gate {sm.get('gate_pass', 0)}/{sm.get('gate_tested', 0)}, bands {sm.get('bands')}, kinds {sm.get('kinds')}")
    print(json.dumps(paths, indent=1))


if __name__ == "__main__":
    main()
