"""Visual evidence: numbered call-outs on frames, original-vs-annotated pairs, and a chainage strip chart.

Why: a reader (engineer, DRSC member, citizen) must see *where* in the picture each finding is and *which* finding
it is. Every annotated frame therefore carries numbered badges that match a legend, colours that follow the
severity scheme used everywhere else in the report, and is paired with the untouched original so the reader can
tell what the tool marked versus what the camera saw.
"""
from __future__ import annotations

import math
import os
import textwrap
from collections import defaultdict
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from ..schemas import Asset, AssetType, AuditReport, Finding, Severity

# BGR colours (status palette: critical / high / medium / low / info) - identical hues to the HTML/PDF severity chips
SEV_BGR: Dict[str, Tuple[int, int, int]] = {
    "critical": (30, 38, 179), "high": (15, 72, 217), "medium": (0, 129, 181), "low": (50, 125, 47), "info": (139, 125, 96),
}
CONTEXT_BGR = (200, 150, 40)   # reference assets (zebra, signal, hump) drawn thin in blue-ish, no badge
FONT = cv2.FONT_HERSHEY_SIMPLEX


def _put_text(img, text, org, scale, color, thick=1, bg=None, pad=4):
    (tw, th), base = cv2.getTextSize(text, FONT, scale, thick)
    x, y = int(org[0]), int(org[1])
    if bg is not None:
        cv2.rectangle(img, (x - pad, y - th - pad), (x + tw + pad, y + base + pad), bg, -1)
    cv2.putText(img, text, (x, y), FONT, scale, color, thick, cv2.LINE_AA)
    return tw, th


def _badge(img, centre, n, color, r):
    cv2.circle(img, centre, r, color, -1)
    cv2.circle(img, centre, r, (255, 255, 255), 2)
    s = r / 14.0
    (tw, th), _ = cv2.getTextSize(str(n), FONT, s, 2)
    cv2.putText(img, str(n), (int(centre[0] - tw / 2), int(centre[1] + th / 2)), FONT, s, (255, 255, 255), 2, cv2.LINE_AA)


def render_frame_overlay(frame_path: str, items: Sequence[Dict], out_path: str, header: str = "",
                         context: Sequence[Dict] = ()) -> Optional[str]:
    """items: [{n, bbox (BBox|None), title, finding_id, severity}], context: [{bbox, label}] reference assets."""
    img = cv2.imread(frame_path)
    if img is None:
        return None
    h, w = img.shape[:2]
    s = max(0.5, min(1.4, w / 1280.0))          # text scale relative to a 1280 px frame
    r = int(16 * s)
    # context assets: thin boxes, small label, no badge
    for c in context:
        b = c.get("bbox")
        if b is None:
            continue
        cv2.rectangle(img, (int(b.x1), int(b.y1)), (int(b.x2), int(b.y2)), CONTEXT_BGR, max(1, int(2 * s)))
        _put_text(img, c.get("label", ""), (int(b.x1) + 3, max(int(b.y1) - 6, 14)), 0.45 * s, (255, 255, 255), 1, bg=CONTEXT_BGR)
    # findings: box + badge
    placed: List[Tuple[int, int]] = []
    for it in items:
        col = SEV_BGR.get(it["severity"], SEV_BGR["info"])
        b = it.get("bbox")
        if b is not None and b.w > 2 and b.h > 2:
            x1, y1, x2, y2 = int(b.x1), int(b.y1), int(b.x2), int(b.y2)
            cv2.rectangle(img, (x1, y1), (x2, y2), col, max(2, int(3 * s)))
            cx, cy = x1 + r, y1 + r
        else:   # no box in this frame (segment-level, or a vision-pass note without coordinates): badges in a row under the header
            k = sum(1 for p in placed if p[1] == int(34 * s) + 6 + 2 * r)
            cx, cy = r + 8 + k * (2 * r + 8), int(34 * s) + 6 + 2 * r
        # avoid stacking badges on top of each other
        while any(abs(cx - px) < 2 * r and abs(cy - py) < 2 * r for px, py in placed):
            cy += 2 * r + 4
        placed.append((cx, cy))
        _badge(img, (cx, cy), it["n"], col, r)
    # header bar
    if header:
        overlay = img.copy()
        cv2.rectangle(overlay, (0, 0), (w, int(34 * s) + 6), (20, 24, 31), -1)
        img = cv2.addWeighted(overlay, 0.75, img, 0.25, 0)
        _put_text(img, header, (10, int(24 * s)), 0.65 * s, (255, 255, 255), max(1, int(2 * s)))
    # legend panel (bottom)
    lines = []
    for it in items:
        if it.get("bbox") is not None:
            loc = ""
        elif it.get("is_segment"):
            loc = "  (whole segment)"
        else:
            loc = f"  (no box - at Ch. {it['chainage_m']:.0f} m{', ' + it['side'] if it.get('side') else ''})" if it.get("chainage_m") is not None else "  (no box)"
        txt = f"{it['n']}  {it['finding_id']}  {it['title']}  [{it['severity'].upper()}]{loc}"
        lines.extend(textwrap.wrap(txt, width=int(70 / s * 1.0)) or [txt])
    max_lines = 9
    extra = 0
    if len(lines) > max_lines:
        extra = len(lines) - max_lines
        lines = lines[:max_lines] + [f"... +{extra} more (see register)"]
    if lines:
        lh = int(22 * s)
        ph = lh * len(lines) + int(16 * s)
        overlay = img.copy()
        cv2.rectangle(overlay, (0, h - ph), (w, h), (20, 24, 31), -1)
        img = cv2.addWeighted(overlay, 0.78, img, 0.22, 0)
        y = h - ph + lh
        for ln in lines:
            # colour chip for the item number at line start
            sev = next((it["severity"] for it in items if ln.startswith(f"{it['n']}  ")), None)
            if sev:
                cv2.rectangle(img, (8, y - int(14 * s)), (8 + int(10 * s), y), SEV_BGR[sev], -1)
            _put_text(img, ln, (8 + int(16 * s), y), 0.5 * s, (240, 240, 240), 1)
            y += lh
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cv2.imwrite(out_path, img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return out_path


def side_by_side(original_path: str, annotated_path: str, out_path: str, target_w: int = 1800) -> Optional[str]:
    a = cv2.imread(original_path); b = cv2.imread(annotated_path)
    if a is None or b is None:
        return None
    h = min(a.shape[0], b.shape[0])
    a = cv2.resize(a, (int(a.shape[1] * h / a.shape[0]), h)); b = cv2.resize(b, (int(b.shape[1] * h / b.shape[0]), h))
    gap = np.full((h, 12, 3), 255, np.uint8)
    img = np.hstack([a, gap, b])
    s = img.shape[1] / target_w
    if s > 1:
        img = cv2.resize(img, (target_w, int(img.shape[0] / s)), interpolation=cv2.INTER_AREA)
    sc = img.shape[1] / 1800.0
    # labels go in their own strip above the images so they never hide the frame header or a badge
    strip_h = int(40 * sc) + 8
    strip = np.full((strip_h, img.shape[1], 3), 255, np.uint8)
    cv2.rectangle(strip, (0, 0), (img.shape[1], strip_h), (20, 24, 31), -1)
    _put_text(strip, "ORIGINAL", (10, int(28 * sc) + 2), 0.75 * sc, (255, 255, 255), 2)
    _put_text(strip, "WHAT THE AUDITOR FLAGGED  (numbers = legend below = register IDs)", (img.shape[1] // 2 + 16, int(28 * sc) + 2), 0.75 * sc, (255, 255, 255), 2)
    img = np.vstack([strip, img])
    cv2.imwrite(out_path, img, [cv2.IMWRITE_JPEG_QUALITY, 86])
    return out_path


CONTEXT_ASSETS = {AssetType.ZEBRA_CROSSING, AssetType.STOP_LINE, AssetType.TRAFFIC_SIGNAL, AssetType.SPEED_HUMP, AssetType.SIGN_STOP,
                  AssetType.SIGN_CAUTIONARY, AssetType.SIGN_MANDATORY, AssetType.SIGN_INFORMATORY, AssetType.SIGN_SPEED_LIMIT}


def build_evidence_gallery(report: AuditReport, out_dir: str, max_frames: int = 60) -> List[Dict]:
    """One annotated frame (and an original|annotated pair) per frame that carries findings. Returns gallery entries."""
    rm = report.road_model
    frames_by = {f.index: f for f in rm.frames}
    by_frame: Dict[int, List[Tuple[int, Finding]]] = defaultdict(list)
    for n, f in enumerate(report.findings, 1):
        if f.evidence and f.evidence[0].frame_index is not None:
            by_frame[f.evidence[0].frame_index].append((n, f))
    ctx_by_frame: Dict[int, List[Dict]] = defaultdict(list)
    for a in rm.assets:
        if a.asset in CONTEXT_ASSETS and a.confidence >= 0.6 and a.best_frame_index is not None and a.bbox_in_best_frame is not None:
            ctx_by_frame[a.best_frame_index].append({"bbox": a.bbox_in_best_frame, "label": a.asset.value.replace("_", " ")})
    gallery: List[Dict] = []
    gdir = os.path.join(out_dir, "evidence", "frames")
    os.makedirs(gdir, exist_ok=True)
    # most findings first, then by chainage, capped
    order = sorted(by_frame.items(), key=lambda kv: (-max(f.risk_score for _, f in kv[1]), kv[0]))[:max_frames]
    for fi, lst in sorted(order, key=lambda kv: kv[0]):
        fr = frames_by.get(fi)
        src = fr.path if fr else (lst[0][1].evidence[0].frame_path if lst[0][1].evidence else None)
        if not src or not os.path.exists(src):
            continue
        items = [{"n": n, "bbox": f.evidence[0].bbox, "title": f.title, "finding_id": f.finding_id, "severity": f.severity.value,
                  "chainage_m": f.chainage_m, "side": f.side, "is_segment": f.chainage_end_m is not None and f.evidence[0].bbox is None and f.side is None}
                 for n, f in lst]
        ch = fr.chainage_m if fr and fr.chainage_m is not None else lst[0][1].chainage_m
        header = f"Frame {fi}  t={fr.t:.0f}s  Ch. {ch:.0f} m   {len(lst)} finding(s)" if fr else f"Ch. {ch:.0f} m"
        ann = render_frame_overlay(src, items, os.path.join(gdir, f"frame_{fi:06d}_annotated.jpg"), header, ctx_by_frame.get(fi, []))
        if not ann:
            continue
        pair = side_by_side(src, ann, os.path.join(gdir, f"frame_{fi:06d}_pair.jpg"))
        gallery.append({"frame_index": fi, "t": fr.t if fr else None, "chainage_m": ch, "original": src, "annotated": ann, "pair": pair,
                        "items": [{"n": n, "finding_id": f.finding_id, "title": f.title, "severity": f.severity.value} for n, f in lst]})
    return gallery


def render_chainage_strip(report: AuditReport, out_path: str) -> Optional[str]:
    """Static strip chart: findings along the chainage, one row per category, marker colour = severity, size = risk."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.lines import Line2D
    except Exception:
        return None
    fs = report.findings
    rm = report.road_model
    if not fs:
        return None
    cats = sorted({f.category for f in fs})
    L = max(rm.length_m, max(f.chainage_end_m or f.chainage_m for f in fs), 30.0)
    hex_of = {"critical": "#b3261e", "high": "#d9480f", "medium": "#b58100", "low": "#2f7d32", "info": "#607d8b"}
    fig_h = 1.1 + 0.42 * len(cats)
    fig, ax = plt.subplots(figsize=(11, fig_h), dpi=200)
    for i, c in enumerate(cats):
        ax.axhspan(i - 0.5, i + 0.5, color="#f3f5f8" if i % 2 else "#ffffff", zorder=0)
    for f in fs:
        y = cats.index(f.category)
        col = hex_of[f.severity.value]
        if f.chainage_end_m and f.chainage_end_m - f.chainage_m > 2:
            ax.plot([f.chainage_m, f.chainage_end_m], [y, y], color=col, lw=6, solid_capstyle="round", alpha=0.85, zorder=2)
        ax.scatter([f.chainage_m], [y], s=30 + 6 * f.risk_score, color=col, edgecolor="white", linewidth=1.2, zorder=3)
    for seg in rm.segments:
        ax.axvline(seg.start_m, color="#d9dee5", lw=0.6, zorder=1)
    ax.set_yticks(range(len(cats))); ax.set_yticklabels([c.replace("_", " ") for c in cats], fontsize=8, color="#1a1a1a")
    ax.set_xlim(-2, L + 2); ax.set_ylim(-0.6, len(cats) - 0.4)
    ax.set_xlabel("Chainage (m) from survey start", fontsize=8, color="#5b6470")
    ax.tick_params(axis="x", labelsize=7, colors="#5b6470"); ax.invert_yaxis()
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color("#d9dee5")
    handles = [Line2D([0], [0], marker="o", color="w", markerfacecolor=hex_of[s], markersize=7, label=s) for s in ("critical", "high", "medium", "low") if any(f.severity.value == s for f in fs)]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.28 - 0.02 * len(cats)), ncol=4, frameon=False, fontsize=7)
    ax.set_title(f"{len(fs)} findings over {rm.length_m:.0f} m - marker size = risk score", fontsize=9, color="#1a1a1a", loc="left")
    fig.tight_layout()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.savefig(out_path, facecolor="white")
    plt.close(fig)
    return out_path
