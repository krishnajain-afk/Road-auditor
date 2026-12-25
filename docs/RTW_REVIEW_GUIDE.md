# Right to Walk frame review guide (schema rtw-1)

Read this before reviewing frames for the Right to Walk (RTW) section of the CFI Road Auditor.
The RTW method is the Right to Walk project's footpath check v1.3 (spec in `cfi_road_auditor/rtw/spec.json`).
The engine (`cfi_road_auditor/rtw/engine.py`) turns your per-frame answers into 100 m "full checks"
(one side of the road each), with the 15-kind obstruction count, the 100 m test, the 10 weighted items, a score and a band.

## What you are looking at

- Walking surveys in Gurugram, one side of the road per folder (`Left` / `Right`). The camera is at eye level:
  Meta glasses (portrait) or a DJI hand-held camera (landscape). Frames are 1 per second; you review a sample.
- Contact sheets show 4 consecutive sampled frames in time order (labelled `<clip> f<index>`). Use the order:
  an object seen in an earlier frame is the same object, not a new one.
- Chainage is estimated from walking speed (1.25 m/s), so frame index N ≈ N × 1.25 m into the clip.

## Honesty rules (most important)

1. Judge only what is visible. If you cannot tell, use `null`. Never guess to fill a field.
2. A thing is an obstruction only if it is **inside the walking zone** of the footpath the walker is on.
   A tree in the verge, a pole behind the kerb line, cars on the carriageway: not obstructions.
3. Count each physical object once (`"new": true` the first time you see it, `"new": false` if it was already
   counted in an earlier frame of the same clip). The engine counts only `new: true`.
4. People are not obstructions. Do not describe people (no faces, clothes or identities) in notes.
5. Do not copy answers from neighbouring frames without looking. Each frame is judged on its own pixels.

## Output: one JSON file per frame

Path: `<review_dir>/<clip>/frame_<index 6 digits>.json`, e.g. `rtw_reviews/IMG_0826/frame_000012.json`.

```json
{
  "schema": "rtw-1",
  "clip": "IMG_0826",
  "frame_index": 12,
  "reviewer": "agent-medicity",
  "usable": true,
  "rtw": {
    "on_footpath": true,
    "stepped_onto_road": false,
    "kinds": [
      {"id": "electric", "new": true, "bbox": [0.62, 0.30, 0.70, 0.95], "note": "lamp post in walking zone, ~1.1 m left"}
    ],
    "clear_width_m": 1.6,
    "two_abreast": "yes",
    "surface": "partly",
    "crossing_in_view": false,
    "crossing": null,
    "slow_traffic": null,
    "side_access_in_view": false,
    "ramp_tactile": null,
    "kerb_height_ok": "yes",
    "dips_to_road_level": false,
    "buffer": true,
    "shade_or_seat": true,
    "streetlight_visible": true,
    "night": false,
    "land_use": "homes",
    "note": "short factual note"
  }
}
```

## Field definitions

| Field | Values | How to decide |
|---|---|---|
| `usable` | bool | `false` if the frame shows sky, ground only, a person close up, motion blur or a non-walk scene. Then leave `rtw` fields `null` (kinds `[]`). |
| `on_footpath` | bool/null | `true` if the walker is on a raised or clearly separated footpath. `false` if walking on the carriageway, shoulder or earth because there is no footpath. |
| `stepped_onto_road` | bool/null | `true` if, at this point, the walker has to leave the footpath for the carriageway (blocked, missing, or walking in the road). This drives the 100 m test. Crossing a junction on a zebra is **not** stepping onto the road. |
| `kinds[]` | list | Obstructions in the walking zone, using exactly these 15 ids (see table below). |
| `clear_width_m` | number/null | Clear walkable width at the narrowest point in view, estimated from pavers (0.2–0.3 m), kerb, adult shoulder width (~0.5 m). |
| `two_abreast` | yes/no/null | `yes` if two adults could walk side by side here (clear width ≥ ~1.2 m). |
| `surface` | yes/partly/no/null | `yes` flat and unbroken; `partly` one or two loose or uneven tiles; `no` holes, missing slabs, broken edges, open drain. |
| `crossing_in_view` | bool | A place to cross the main road or a side road is visible in this frame. |
| `crossing` | yes/partly/no/null | Only if `crossing_in_view`. `yes` raised table / hump at the crossing, refuge island you can wait on, or a signal with a pedestrian phase; `partly` painted zebra only; `no` nothing to help. |
| `slow_traffic` | yes/no/null | Only where you can see the carriageway someone would cross. `no` if a child or older person would have to run (multi-lane, fast free-flow, no calming). `yes` if traffic is calmed (signal stopped, hump, narrow and slow). |
| `side_access_in_view` | bool | A side road, gate, driveway or crossing kerb is in view. |
| `ramp_tactile` | yes/no/null | Only if `side_access_in_view`. `yes` only if there is a slope (no step) **and** ribbed/dotted tactile tiles. Otherwise `no`. |
| `kerb_height_ok` | yes/no/null | Is the step up from the road onto the footpath lower than a phone held upright (~150 mm)? Judge from kerb stones (a standard kerb is ~150 mm). |
| `dips_to_road_level` | bool/null | `true` if the footpath drops to road level here for a gate, lane or driveway. |
| `buffer` | bool/null | `true` if a raised kerb edge, grass strip or tree line separates the walker from moving traffic. A painted line alone is `false`. |
| `shade_or_seat` | bool/null | `true` if the walker is under tree shade or a shelter, or a seat is visible. |
| `streetlight_visible` | bool/null | Street light poles visible along the footpath. (Whether they work is only known at night.) |
| `night` | bool | Frame is after dark. |
| `land_use` | homes/shops/city/sensitive/other/null | What sits beside the footpath (`sensitive` = school, hospital, bus stop or market within view). |

## The 15 kinds

| id | Count when, in the walking zone… |
|---|---|
| `parked` | a car, auto or two-wheeler stands on the footpath |
| `vendor` | a cart, stall, khokha or tin shed leaves **no** way past (otherwise do not count) |
| `shop` | goods, counter, platform, steps or canopy extend from a shop or house |
| `ramp` | a private ramp, fence, lawn or guard cabin is built over the footpath |
| `electric` | electric pole, lamp post, transformer, feeder pillar or junction box stands in it |
| `green` | a tree trunk, tree guard, hedge or branch below head height (2.2 m) narrows it |
| `manhole` | a manhole or drain is open, uncovered, missing a slab, or sunk |
| `slab` | pavers lifted, slabs sunk/broken/missing, a pothole in the footpath |
| `dug` | a trench or cable cut left open or back-filled with rubble, soil heap from digging |
| `waste` | malba, building material, garbage heap or dumping point |
| `furniture` | signboard, hoarding, unipole, bus shelter, barricade, toilet or bridge stairs |
| `water` | standing water, mud or silt you must walk around |
| `riding` | a two-wheeler is riding on the footpath |
| `cattle` | stray cattle or dogs block the way |
| `shrine` | a shrine, statue or memorial occupies the walkway |

## Lead-auditor rulings (apply to every road)

1. **Posts and poles:** count only if the base stands on the walking surface. Delineator posts on the kerb line are
   not counted. A traffic-signal pole or lamp post on the paving is `electric`; a sign pole or hoarding leg on the
   paving is `furniture`.
2. **Unpaved stretch behind the kerb:** the walker is still on a raised, separated strip: `on_footpath: true`,
   `surface: "no"`, and one `slab` (new) where the paving stops. Use `on_footpath: false` only when there is no kerb
   or separation at all (walking on the shoulder or in the road).
3. **Judge crossings and ramps only up close:** set `crossing` and `ramp_tactile` only when the kerb edge of that
   crossing or side road is near enough to see (roughly within 15 m, in the lower half of the frame). Farther away,
   keep `crossing_in_view` / `side_access_in_view` true but leave the rating `null`.
4. **Kerb height:** judge `kerb_height_ok` whenever the road-side kerb face is visible near the walker. A single
   standard kerb stone (~150 mm) is `yes`; a footpath top clearly higher than one kerb stone (two courses, or a step
   that reaches above a car's wheel hub) is `no`. Leave `null` only when the kerb face is not visible.
5. **A pit of missing pavers** is `slab`; use `manhole` only when you can see a chamber, pipe, drain channel or a
   missing or broken cover.

6. **Bounding boxes are evidence crops:** the bbox must sit tightly on the counted object itself (the trunk base, the
   open chamber, the pole), in normalised coordinates of the full frame — not on a neighbouring object, not on the
   carriageway, not the whole frame. Place it on the full frame image, not the contact sheet (the sheet cell has black
   borders that shift coordinates). QA found misplaced boxes on two roads; check every box before reporting.
7. **Trees:** a trunk or tree guard counts as `green` when its base stands on the paved walking surface (inside the kerb
   line), the same test as posts. Trunks on the earth verge or fence line with the paving clear beside them are not
   counted. When trees stand every few metres, match each trunk across frames by its position relative to fixed
   things (signs, poles, gaps) so the same trunk is not counted twice.

8. **Width is the built footpath minus fixed or parked things:** people standing or walking never reduce
   `clear_width_m` or `two_abreast`. If a crowd hides the footpath edge, use the width seen in a nearby frame of the
   same stretch, or `null`.

9. **Same object across clips of one side:** clips of a side follow each other. An object seen at the start of a clip
   that was already counted at the end of the previous clip (same landmarks) is `new: false`.
10. **Standing still:** if the walker stops or loops (consecutive frames show the same spot), say so in `note` and
    report it, so the lead auditor can correct the distance for that clip.

## Sampling and pace

Review every sampled frame in your sheets. A sheet takes 4 frames; write 4 JSON files. Work in time order.
When finished, run the validator and fix every error before reporting:

```bash
cd "/Users/krishnajaincfi/Road Auditor/repo" && .venv/bin/python -m cfi_road_auditor.rtw.validate <review_dir>
```

Report back: frames reviewed, frames marked unusable, count per kind, number of `stepped_onto_road` frames,
and any frame you were unsure about (clip + index + why).
