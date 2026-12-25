# Right to Walk coverage: what the CFI Road Auditor can check from walk video

Status as of 25 Dec 2026 (tool v0.4 + `cfi_road_auditor/rtw`). "Before" is the tool as found in the repo; "Now" adds the
Right to Walk (RTW) section: per-frame review schema `rtw-1`, the 100 m checks, the project's own scoring (ported from
`righttowalk/src/app.js` @1b379ca) and the RTW outputs (JSON, dataset rows, XLSX, HTML section).

Legend: **Yes** = checked from video; **Partly** = checked with a stated limit; **No** = cannot be checked from video.

## The 15 obstruction kinds

| # | Kind | Before (IRC checklist) | Now (RTW section) | Limit |
|---|---|---|---|---|
| 1 | Parked vehicles | Yes (parked_car / two_wheeler / auto) | Yes | only vehicles on the footpath, not on the carriageway |
| 2 | Vendor cart, stall, tin shed | Partly (hawker, permanent_stall) | Yes | "no way past" is judged from the frame |
| 3 | Shop spilling onto it | Yes (shop_extension, steps) | Yes | |
| 4 | Private ramp or fence | Yes (private_ramp) | Yes | |
| 5 | Electric pole, box, transformer | Yes (pole, transformer, feeder pillar, box) | Yes | owner (DHBVN vs street-light wing) not identified from video |
| 6 | Tree or bushes | Yes (tree, open tree pit) | Yes | 2.2 m headroom estimated |
| 7 | Open manhole or drain | Yes (open_drain, cover_missing) | Yes | only if the chamber or drain is visible |
| 8 | Broken, uneven, missing tiles | Yes (surface_condition, potholes) | Yes | 5 mm joint gaps cannot be measured from video |
| 9 | Dug up and left | Partly (work_zone trench) | Yes | |
| 10 | Malba or garbage | Yes (debris, garbage, construction material) | Yes | |
| 11 | Signboard, bus stop, furniture | Yes (signpost, bus shelter, hoarding) | Yes | 100 mm projection rule not measurable |
| 12 | Waterlogged or silted | Partly (ponding) | Yes | dry-season video shows silt, not monsoon waterlogging |
| 13 | Two-wheelers riding on it | **No** | Yes | only if a rider is caught on camera |
| 14 | Stray cattle or dogs | Partly (animal hazard, not footpath-specific) | Yes | only if present at the time |
| 15 | Shrine, statue, memorial | **No** | Yes | |

Each object is counted once (`new: true` on first sight), as the app counts one tap per thing.

## The 100 m test and the 10 scored items

| Item | Weight | Before | Now | How it is answered from video |
|---|---|---|---|---|
| 100 m without stepping onto the road | gate | **No** (a per-frame flag existed, no 100 m logic) | Yes | "No" if the walker had to step onto the road at any reviewed point in the 100 m |
| i1 Footpath present | 20 | Yes | Yes | raised or kerb-separated footpath in at least half the reviewed frames |
| i2 Clear of obstructions | 15 | Partly | Yes | the project's own suggestion rule from the kinds counted (≥4 things, or ≥3 with one off/fall, or ≥2 off/fall = No) |
| i3 A real crossing | 15 | Partly (crossing type) | Yes | best crossing seen up close; "No" (marked inferred) if no crossing point appears in the 100 m |
| i4 Slow enough to cross | 12 | **No** (posted speed only) | Partly | reviewer judgement of free-flow traffic and calming; not a speed measurement (the app says the same) |
| i5 Wide enough for two | 8 | Partly (clear width) | Yes | narrowest point in the 100 m |
| i6 Ramps and tactile tiles | 8 | Yes (kerb_ramps, tactile) | Yes | only at side roads, gates and crossings seen up close; left out if none |
| i7 Level surface | 7 | Yes | Yes | worst surface seen, plus the project rule (manhole, slab or dug = No; water = Partly) |
| i8 Lit at night | 7 | **No** in daytime video | Partly | "Can't tell" in daytime video (left out of the score, as in the app); needs a night walk |
| i9 Footpath height and continuity | 4 | Partly (kerb height, property access) | Yes | kerb higher than one standard kerb stone, or any dip to road level at a gate = No |
| i10 Buffer, shade, seating | 4 | Partly (guardrail, verge) | Yes | buffer in most frames and shade or a seat in most frames |
| Opinion: 10-year-old or grandmother | not scored | No | **No** | a person's opinion; not inferred from video |

Score and band: yes = full weight, partly = half, no = 0; "can't tell" left out and the score rescaled over the rest;
no footpath forces the footpath items to No; a No on the 100 m test is always red. Identical to `scoreOf()` in the app.

## Road questions, owners and location

| Item | Status | Note |
|---|---|---|
| Central divider, lanes each way | Yes | set per road in `rtw_config.json` from the video |
| Buses / through traffic | Partly | from what is seen during the walk |
| Gates opening onto the road | Partly | from the walk |
| Land use beside the stretch | Yes | per frame, majority per 100 m |
| People walking past in 5 minutes | **No** | needs a 5-minute stationary count |
| Road owner | Partly | GMDA for master sector-dividing roads (the spec's own rule); others "to confirm" |
| Start/end location of each 100 m | Partly | needs a GPS track; without one, chainage is estimated from walking speed (1.25 m/s) |
| Photos per check | Yes | frame references for every count (`evidence`) |

## What still needs a person on site
- The 100 m test is inferred from footage: a reviewer sees where the walker stepped down, not every metre.
- Lighting (i8) needs a night walk. Pedestrian counts need a 5-minute count. The opinion question needs a person.
- Every result is a draft for a CFI auditor to confirm before it is published or sent to an agency.
