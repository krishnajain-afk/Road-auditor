import cv2
import numpy as np

from cfi_road_auditor.eval.synth import SceneSpec, render
from cfi_road_auditor.geometry.camera import IPM, build_camera, calibrate_pitch_from_frames, estimate_vanishing_point
from cfi_road_auditor.perception.classical import ClassicalDetector
from cfi_road_auditor.schemas import AssetType, FrameRef


def _scene(**kw):
    spec = SceneSpec(**kw)
    img, gt, cam = render(spec)
    return spec, img, gt, cam


def test_vanishing_point_recovers_pitch():
    for pitch in (1.5, 3.0, 5.5):
        spec, img, gt, true_cam = _scene(pitch_deg=pitch, seed=3)
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        cam = build_camera(spec.width_px, spec.height_px, spec.hfov_deg, spec.cam_height_m, 2.0)
        cam = calibrate_pitch_from_frames([g], cam)
        assert abs(cam.pitch_deg - pitch) < 0.4, (pitch, cam.pitch_deg)


def test_classical_detects_zebra_stop_hump_and_measures():
    spec, img, gt, cam = _scene(zebra_at_m=12, zebra_stripe_m=0.5, stop_line_at_m=9.5, potholes=[(0.8, 9, 0.6, 0.5)],
                                signs=[("cautionary", 4.5, 18), ("stop", -4.4, 22)], signal_at=(4.2, 20), pitch_deg=3.0)
    det = ClassicalDetector(cam)
    dets = det.detect(img, FrameRef(index=0, t=0.0, path="x"), cam)
    by = {}
    for d in dets:
        by.setdefault(d.asset, []).append(d)
    z = by[AssetType.ZEBRA_CROSSING][0]
    assert abs(z.attributes["stripe_width_m"] - 0.5) < 0.1
    assert abs(z.attributes["forward_m"] - 12) < 1.0
    assert AssetType.STOP_LINE in by and abs(by[AssetType.STOP_LINE][0].attributes["forward_m"] - 9.5) < 1.0
    assert AssetType.POTHOLE in by
    p = by[AssetType.POTHOLE][0]
    assert abs(p.attributes["forward_m"] - 9) < 1.0 and abs(p.attributes["lateral_m"] - 0.8) < 0.5
    assert AssetType.SIGN_CAUTIONARY in by and AssetType.SIGN_STOP in by and AssetType.TRAFFIC_SIGNAL in by
    m = det.last_metrics
    assert abs(m["carriageway_width_m"] - 7.0) < 0.35
    assert m["lane_widths_m"] and abs(np.median(m["lane_widths_m"]) - 3.5) < 0.2
    # zebra scale hint ~ 1.0 when the height is right
    assert det.last_scale_hint is not None and abs(det.last_scale_hint - 1.0) < 0.1


def test_hump_not_confused_with_zebra():
    spec, img, gt, cam = _scene(hump_at_m=11, hump_marked=True, pitch_deg=3.0, seed=5)
    dets = ClassicalDetector(cam).detect(img, FrameRef(index=0, t=0.0, path="x"), cam)
    types = [d.asset for d in dets]
    assert AssetType.SPEED_HUMP in types and AssetType.ZEBRA_CROSSING not in types
    spec, img, gt, cam = _scene(zebra_at_m=11, pitch_deg=3.0, seed=6)
    dets = ClassicalDetector(cam).detect(img, FrameRef(index=0, t=0.0, path="x"), cam)
    types = [d.asset for d in dets]
    assert AssetType.ZEBRA_CROSSING in types and AssetType.SPEED_HUMP not in types


def test_sign_on_a_person_is_dropped():
    from cfi_road_auditor.perception.fusion import drop_signs_on_people
    from cfi_road_auditor.schemas import AssetType, BBox, Detection, Source
    person = Detection(asset=AssetType.PEDESTRIAN, label="person", confidence=0.9, bbox=BBox(x1=100, y1=100, x2=200, y2=400), frame_index=3, frame_t=3.0, source=Source.YOLO)
    logo = Detection(asset=AssetType.SIGN_STOP, label="stop sign", confidence=0.99, bbox=BBox(x1=130, y1=180, x2=170, y2=220), frame_index=3, frame_t=3.0, source=Source.YOLO)
    real = Detection(asset=AssetType.SIGN_STOP, label="stop sign", confidence=0.9, bbox=BBox(x1=600, y1=50, x2=680, y2=130), frame_index=3, frame_t=3.0, source=Source.YOLO)
    kept = drop_signs_on_people([person, logo, real])
    assert logo not in kept and real in kept and person in kept


def test_classical_only_sign_clusters_stay_unconfirmed():
    """Four colour-blob sightings of one red banner must not multiply into a 0.99 stop sign (video-444 Ch. 65 regression)."""
    from cfi_road_auditor.perception.fusion import fuse
    from cfi_road_auditor.schemas import AssetType, BBox, CameraModel, Detection, FrameRef, Source
    cam = CameraModel(width_px=1280, height_px=720, fx=900, fy=900, cx=640, cy=360, pitch_deg=3)
    frames = {i: FrameRef(index=i, t=float(i), path=f"f{i}.jpg", chainage_m=60.0 + i) for i in range(4)}
    edge = [Detection(asset=AssetType.SIGN_STOP, label="stop_sign", confidence=0.55, bbox=BBox(x1=0, y1=300, x2=34, y2=323),
                      frame_index=i, frame_t=float(i), source=Source.CLASSICAL, chainage_m=65.0) for i in range(4)]
    mid = [Detection(asset=AssetType.SIGN_MANDATORY, label="mandatory_circle", confidence=0.5, bbox=BBox(x1=600, y1=200, x2=640, y2=240),
                     frame_index=i, frame_t=float(i), source=Source.CLASSICAL, chainage_m=30.0) for i in range(4)]
    learned = [Detection(asset=AssetType.SIGN_SPEED_LIMIT, label="speed limit", confidence=0.8, bbox=BBox(x1=700, y1=200, x2=760, y2=260),
                         frame_index=i, frame_t=float(i), source=Source.YOLO, chainage_m=100.0) for i in range(4)]
    assets = {a.asset: a for a in fuse(edge + mid + learned, frames, cam, survey_mode="walk")}
    assert assets[AssetType.SIGN_STOP].confidence <= 0.45          # clipped at the frame edge
    assert assets[AssetType.SIGN_MANDATORY].confidence <= 0.7      # classical-only, never "confirmed"
    assert assets[AssetType.SIGN_SPEED_LIMIT].confidence > 0.9     # learned detector keeps its evidence weight
