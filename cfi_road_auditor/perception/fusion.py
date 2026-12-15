"""Temporal fusion: many per-frame detections -> de-duplicated, chainage-referenced Assets.

Strategy (works for sparse 1 fps sampling where IoU tracking fails):
  1. Project each detection to ground (IPM) when it is a road-plane object; estimate chainage =
     frame chainage + forward distance.  For vertical objects use frame chainage + a nominal range.
  2. Cluster per AssetType along chainage with a type-specific gate (e.g. 8 m for potholes, 25 m for signs,
     40 m for zebra crossings) and lateral side agreement.
  3. Asset confidence = 1 - prod(1 - conf_i) capped, boosted by the number of frames in which it was seen.
Moving objects (vehicles, pedestrians, animals) are not de-duplicated into assets; they are counted per segment.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Dict, List, Optional, Sequence

import numpy as np

from ..geometry.camera import IPM
from ..schemas import Asset, AssetType, CameraModel, Detection, FrameRef, Source

ROAD_PLANE = {AssetType.POTHOLE, AssetType.CRACK_LONGITUDINAL, AssetType.CRACK_TRANSVERSE, AssetType.CRACK_ALLIGATOR,
              AssetType.PATCH, AssetType.ZEBRA_CROSSING, AssetType.STOP_LINE, AssetType.SPEED_HUMP, AssetType.RUMBLE_STRIP,
              AssetType.MANHOLE, AssetType.OPEN_MANHOLE, AssetType.WATERLOGGING, AssetType.DEBRIS, AssetType.LANE_LINE,
              AssetType.CENTRE_LINE, AssetType.EDGE_LINE, AssetType.GIVE_WAY_MARKING, AssetType.ARROW_MARKING,
              AssetType.HATCHING, AssetType.YELLOW_BOX, AssetType.KERB}
MOVING = {AssetType.PEDESTRIAN, AssetType.CYCLIST, AssetType.MOTORCYCLE, AssetType.CAR, AssetType.AUTO_RICKSHAW,
          AssetType.BUS, AssetType.TRUCK, AssetType.ANIMAL}
# per-frame exposure counts: moving road users plus parked vehicles (which are also kept as assets for evidence)
COUNTED = MOVING | {AssetType.PARKED_VEHICLE}
GATE_M = defaultdict(lambda: 15.0, {
    AssetType.POTHOLE: 6.0, AssetType.CRACK_LONGITUDINAL: 10.0, AssetType.CRACK_TRANSVERSE: 6.0, AssetType.CRACK_ALLIGATOR: 10.0,
    AssetType.ZEBRA_CROSSING: 30.0, AssetType.STOP_LINE: 25.0, AssetType.SPEED_HUMP: 25.0, AssetType.RUMBLE_STRIP: 20.0,
    AssetType.TRAFFIC_SIGNAL: 40.0, AssetType.SIGN_STOP: 30.0, AssetType.SIGN_MANDATORY: 30.0, AssetType.SIGN_CAUTIONARY: 30.0,
    AssetType.SIGN_INFORMATORY: 30.0, AssetType.SIGN_UNKNOWN: 30.0, AssetType.POLE: 25.0, AssetType.STREET_LIGHT: 25.0,
    AssetType.LANE_LINE: 1e9, AssetType.CENTRE_LINE: 1e9, AssetType.KERB: 60.0, AssetType.MANHOLE: 6.0,
    AssetType.GUARDRAIL: 1e9, AssetType.MEDIAN: 1e9, AssetType.CRASH_BARRIER: 200.0, AssetType.FOOTPATH: 1e9,
    AssetType.INTERSECTION: 80.0, AssetType.WORK_ZONE: 80.0, AssetType.CONSTRUCTION: 40.0, AssetType.SCHOOL_ZONE: 200.0,
})
SIGN_LIKE = {AssetType.SIGN_STOP, AssetType.SIGN_MANDATORY, AssetType.SIGN_CAUTIONARY, AssetType.SIGN_GIVE_WAY, AssetType.SIGN_INFORMATORY,
             AssetType.SIGN_UNKNOWN, AssetType.SIGN_SPEED_LIMIT, AssetType.SIGN_PEDESTRIAN_CROSSING, AssetType.SIGN_SPEED_BREAKER, AssetType.SIGN_SCHOOL}
NOMINAL_RANGE_M = 15.0   # for objects we cannot project (above horizon)


def localise(det: Detection, frame: FrameRef, ipm: IPM, half_width_m: Optional[float] = None) -> None:
    """Fill det.ground_xy_m / ground_size_m / chainage_m / geo in place. `half_width_m` = carriageway half width in
    this frame (for lateral offsets of roadside objects)."""
    cam = ipm.cam
    if det.bbox is None:
        det.chainage_m = frame.chainage_m
        det.geo = frame.geo
        return
    fwd = NOMINAL_RANGE_M
    if det.asset in ROAD_PLANE:
        gs = ipm.bbox_ground_size(det.bbox.x1, det.bbox.y1, det.bbox.x2, det.bbox.y2)
        if gs:
            w, l, lat, fwd = gs
            det.ground_xy_m = (lat, fwd)
            det.ground_size_m = (w, l)
    else:
        g = ipm.pixel_to_ground(det.bbox.cx, det.bbox.y2)
        if g and 1.0 < g[1] < 80.0:
            det.ground_xy_m = g
            fwd = g[1]
    if "forward_m" in det.attributes:
        fwd = float(det.attributes["forward_m"])
        if det.ground_xy_m is None and "lateral_m" in det.attributes:
            det.ground_xy_m = (float(det.attributes["lateral_m"]), fwd)
    elif det.asset in (AssetType.TRAFFIC_SIGNAL,) and det.bbox is not None:
        fwd = float(np.clip(ipm.range_from_width(det.bbox.w, 0.35), 5, 80))   # signal head ~300-350 mm wide
        det.attributes["forward_m"] = round(fwd, 1)
        det.ground_xy_m = ((det.bbox.cx - cam.cx) / cam.fx * fwd, fwd)
        if det.bbox.w >= 14 and fwd <= 40:
            det.attributes["mounting_height_m"] = round(ipm.height_above_ground(det.bbox.y2, fwd), 2)
    elif det.asset in (AssetType.SIGN_STOP, AssetType.SIGN_UNKNOWN) and det.bbox is not None:
        fwd = float(np.clip(ipm.range_from_width(det.bbox.w, 0.75), 4, 80))
        det.attributes["forward_m"] = round(fwd, 1)
        det.ground_xy_m = ((det.bbox.cx - cam.cx) / cam.fx * fwd, fwd)
        if det.bbox.w >= 22 and fwd <= 40:
            det.attributes.setdefault("mounting_height_m", round(ipm.height_above_ground(det.bbox.y2, fwd), 2))
    if det.asset in (AssetType.POLE, AssetType.STREET_LIGHT, AssetType.TREE) and "lateral_m" in det.attributes:
        half = float(half_width_m) if half_width_m else 3.5
        det.attributes["lateral_offset_m"] = round(max(0.0, abs(float(det.attributes["lateral_m"])) - half), 2)
    if det.asset in SIGN_LIKE and "lateral_m" in det.attributes and half_width_m:
        det.attributes.setdefault("lateral_offset_m", round(max(0.0, abs(float(det.attributes["lateral_m"])) - float(half_width_m)), 2))
    det.chainage_m = (frame.chainage_m or 0.0) + fwd
    det.geo = frame.geo


def frame_half_widths(frame_metrics: Dict[int, Dict]) -> Dict[int, float]:
    """Carriageway half width per frame index (pure function; passed explicitly into fuse - no module state)."""
    out: Dict[int, float] = {}
    for k, m in (frame_metrics or {}).items():
        w = m.get("carriageway_width_m")
        if w:
            out[k] = float(w) / 2
    return out


def _side(det: Detection, cam: CameraModel) -> str:
    if det.ground_xy_m is not None:
        lat = det.ground_xy_m[0]
        return "left" if lat < -1.0 else ("right" if lat > 1.0 else "centre")
    if det.bbox is None:
        return "centre"
    return "left" if det.bbox.cx < cam.width_px * 0.4 else ("right" if det.bbox.cx > cam.width_px * 0.6 else "centre")




def physically_plausible(d: Detection) -> bool:
    """Reject detections whose recovered geometry cannot belong to the claimed asset (murals read as signs, sky blobs
    projected to kilometres, etc.). Keeps VLM detections (no geometry) untouched."""
    if d.source == Source.VLM:
        return True
    mh = d.attributes.get("mounting_height_m")
    if d.asset in SIGN_LIKE and mh is not None and not (0.6 <= mh <= 6.5):
        return False
    if d.asset in (AssetType.POTHOLE, AssetType.CRACK_LONGITUDINAL, AssetType.CRACK_TRANSVERSE, AssetType.CRACK_ALLIGATOR, AssetType.PATCH,
                   AssetType.MANHOLE, AssetType.OPEN_MANHOLE, AssetType.DEBRIS, AssetType.WATERLOGGING):
        if d.ground_size_m and (d.ground_size_m[0] > 5.0 or d.ground_size_m[1] > 8.0):
            return False
    if d.asset in ROAD_PLANE:
        if d.ground_xy_m and d.ground_xy_m[1] > 60.0:
            return False
    if d.ground_xy_m and d.ground_xy_m[1] > 120.0:
        return False
    return True


def drop_signs_on_people(detections: Sequence[Detection], min_overlap: float = 0.7) -> List[Detection]:
    """A logo on a T-shirt or a bag reads as a 'stop sign' to COCO detectors. A sign box that lies mostly (>= min_overlap of
    its own area) inside a pedestrian box of the same frame is not a road sign."""
    people: Dict[int, List] = defaultdict(list)
    for d in detections:
        if d.asset == AssetType.PEDESTRIAN and d.bbox is not None:
            people[d.frame_index].append(d.bbox)
    if not people:
        return list(detections)
    out = []
    for d in detections:
        if d.asset in SIGN_LIKE and d.bbox is not None and people.get(d.frame_index):
            b = d.bbox
            area = max(1.0, b.w * b.h)
            inside = False
            for pb in people[d.frame_index]:
                ix = max(0.0, min(b.x2, pb.x2) - max(b.x1, pb.x1)); iy = max(0.0, min(b.y2, pb.y2) - max(b.y1, pb.y1))
                if ix * iy / area >= min_overlap:
                    inside = True; break
            if inside:
                continue
        out.append(d)
    return out


def fuse(detections: Sequence[Detection], frames: Dict[int, FrameRef], cam: CameraModel, max_chainage: Optional[float] = None,
         survey_mode: str = "drive", half_widths: Optional[Dict[int, float]] = None) -> List[Asset]:
    ipm = IPM(cam)
    half_widths = half_widths or {}
    detections = drop_signs_on_people(detections)
    by_type: Dict[AssetType, List[Detection]] = defaultdict(list)
    for d in detections:
        fr = frames.get(d.frame_index)
        if fr is None:
            continue
        if d.chainage_m is None:
            localise(d, fr, ipm, half_widths.get(d.frame_index))
        if survey_mode == "walk" and d.source != Source.VLM:
            d.attributes.pop("mounting_height_m", None)   # head-worn camera pitch is not stable enough for heights
        if d.asset in MOVING:
            continue
        if not physically_plausible(d):
            continue
        if max_chainage is not None and d.chainage_m is not None and d.chainage_m > max_chainage + 80.0:
            continue
        by_type[d.asset].append(d)
    assets: List[Asset] = []
    counter = 0
    for atype, dets in by_type.items():
        dets.sort(key=lambda d: d.chainage_m or 0.0)
        gate = GATE_M[atype]
        clusters: List[List[Detection]] = []
        for d in dets:
            placed = False
            for cl in clusters[-6:]:
                last = cl[-1]
                same_side = _side(d, cam) == _side(last, cam) or atype in (AssetType.ZEBRA_CROSSING, AssetType.STOP_LINE, AssetType.SPEED_HUMP, AssetType.RUMBLE_STRIP,
                                                                           AssetType.TRAFFIC_SIGNAL, AssetType.INTERSECTION, AssetType.WORK_ZONE)
                if abs((d.chainage_m or 0) - (last.chainage_m or 0)) <= gate and same_side:
                    cl.append(d); placed = True; break
            if not placed:
                clusters.append([d])
        for cl in clusters:
            counter += 1
            best = max(cl, key=lambda d: d.confidence)
            fr = frames.get(best.frame_index)
            p_miss = float(np.prod([1 - min(0.95, d.confidence) for d in cl]))
            n_frames = len({d.frame_index for d in cl})
            conf = 1 - p_miss
            if n_frames >= 2:
                conf = min(0.99, conf + 0.05 * (n_frames - 1))
            if all(d.attributes.get("proxy_class") for d in cl):   # COCO proxy classes never become confident on their own
                conf = min(conf, 0.55)
            if atype in SIGN_LIKE and all(d.source == Source.CLASSICAL for d in cl):
                # Colour-blob sightings of the same banner in consecutive frames are not independent evidence: a red shop
                # board seen four times is still a red shop board. Classical-only sign clusters stay "needs confirmation".
                conf = min(conf, 0.7)
                b = best.bbox
                if b is not None and (b.x1 <= 1 or b.y1 <= 1 or b.x2 >= cam.width_px - 1):
                    conf = min(conf, 0.45)   # plate clipped at the frame edge: shape and fill are unreliable
            if survey_mode == "walk" and atype == AssetType.POTHOLE and n_frames < 2 and all(d.source != Source.VLM for d in cl):
                conf = min(conf, 0.45)   # single-frame learned detections on paver footpaths are unvalidated (joints, shadows)
            # single low-confidence classical pothole observations are kept but flagged
            attrs: Dict = {"n_frames": n_frames}
            for d in cl:
                for k, v in d.attributes.items():
                    if k in ("frame_metrics", "model"):
                        continue
                    attrs.setdefault(k, v)
            # median of numeric attributes; booleans by majority vote with "any False wins" for safety flags
            SAFETY_FLAGS = {"marked", "working", "signed", "barricaded", "covered", "flush"}
            for k in list(attrs):
                raw = [d.attributes.get(k) for d in cl if d.attributes.get(k) is not None]
                if len(raw) < 2:
                    continue
                if all(isinstance(v, bool) for v in raw):
                    attrs[k] = (not any(v is False for v in raw)) if k in SAFETY_FLAGS else (sum(raw) * 2 > len(raw))
                elif all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in raw):
                    attrs[k] = float(np.median(raw))
            sizes = [d.ground_size_m for d in cl if d.ground_size_m]
            size = tuple(float(np.median([s[i] for s in sizes])) for i in (0, 1)) if sizes else None
            ch = float(np.median([d.chainage_m or 0 for d in cl]))
            sources = sorted({d.source for d in cl}, key=lambda s: s.value)
            assets.append(Asset(
                asset_id=f"A{counter:04d}", asset=atype, chainage_m=ch,
                chainage_end_m=(ch + size[1]) if size and atype == AssetType.ZEBRA_CROSSING else None,
                geo=best.geo, side=_side(best, cam), confidence=float(conf), n_observations=len(cl),
                best_frame_index=best.frame_index, best_frame_path=fr.path if fr else None,
                bbox_in_best_frame=best.bbox, size_m=size, attributes=attrs, sources=sources))
    assets = _dedupe_signs(assets)
    assets.sort(key=lambda a: a.chainage_m)
    for i, a in enumerate(assets, 1):
        a.asset_id = f"A{i:04d}"
    return assets


_SIGN_TYPES = {AssetType.SIGN_STOP, AssetType.SIGN_MANDATORY, AssetType.SIGN_CAUTIONARY, AssetType.SIGN_GIVE_WAY,
               AssetType.SIGN_INFORMATORY, AssetType.SIGN_UNKNOWN, AssetType.SIGN_SPEED_LIMIT}


def _dedupe_signs(assets: List[Asset], gate_m: float = 12.0) -> List[Asset]:
    """One physical plate can be labelled differently frame to frame (STOP octagon vs mandatory ring). Keep the label
    with the most observations (then confidence) among sign assets on the same side within `gate_m`."""
    signs = sorted([a for a in assets if a.asset in _SIGN_TYPES], key=lambda a: a.chainage_m)
    others = [a for a in assets if a.asset not in _SIGN_TYPES]
    kept: List[Asset] = []
    for a in signs:
        merged = False
        for k in kept:
            if abs(k.chainage_m - a.chainage_m) <= gate_m and (k.side == a.side or "centre" in (k.side, a.side)):
                winner, loser = (k, a) if (k.n_observations, k.confidence) >= (a.n_observations, a.confidence) else (a, k)
                winner.n_observations += loser.n_observations
                winner.attributes.setdefault("alternative_labels", []).append(loser.asset.value)
                if winner is a:
                    kept.remove(k); kept.append(a)
                merged = True
                break
        if not merged:
            kept.append(a)
    return others + kept


def count_moving_per_frame(detections: Sequence[Detection]) -> Dict[int, Dict[str, int]]:
    out: Dict[int, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for d in detections:
        if d.asset in COUNTED:
            out[d.frame_index][d.asset.value] += 1
    return out
