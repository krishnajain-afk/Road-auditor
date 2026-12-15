# CFI Road Auditor - plain-language overview

*For people who are not engineers: programme leads, municipal officers, traffic police, journalists, volunteers.*

## What it is

A piece of software that watches a road video (from a phone, dash-cam, action camera or smart glasses) and writes a
**road safety audit** the way a trained auditor would: a numbered list of problems, each tied to the Indian rule it breaks
(IRC codes, MoRTH notifications, accessibility guidelines), rated for risk, with a photo showing exactly what is wrong,
the fix, and the agency that owns the fix.

It was built for **Right to Walk** work: footpaths, crossings, kerb ramps, tactile paving, bollards, trees and poles in
the walkway, parked vehicles, open drains, trenches, bus stops, school zones. It also audits the carriageway when the
camera is on a vehicle: lane widths, markings, signs, humps, curves, potholes.

## What you give it

- A video walking along the footpath **or** driving along the road (1 to 10 minutes per stretch is ideal).
- Optionally a GPS track from a phone app, so every problem gets a map pin.
- The road type (local street, arterial, highway), posted speed if known, and the camera height.

## What you get back

| Output | Who uses it |
|---|---|
| **PDF report** with a summary, a map strip of where the problems are, annotated photos and a finding sheet per problem | Everyone; attach it to a complaint, a DRSC agenda or a press note |
| **Excel register** with one row per finding and columns for the authority's response and closure date | Engineers, auditors, follow-up tracking |
| **KML / GeoJSON** pins | Google Earth, QGIS, municipal GIS |
| **AutoCAD DXF strip plan** | Design consultants |
| **HTML** version | Sharing by link, phones |

Every photo in the report comes as a pair: the original frame on the left, and on the right the same frame with each
problem boxed and numbered. The numbers match the legend under the picture and the IDs in the register, so a reader
can tell at a glance *what* was flagged and *where*.

## How it decides something is a problem

The tool holds **113 written rules**. Each rule is a sentence from an Indian standard turned into a check, for example:

- "Footpath clear width shall be at least 1.8 m" (IRC:103-2012) → measured from the picture.
- "Every crossing needs a kerb ramp no steeper than 1 in 12" (IRC:103 / Harmonised Guidelines 2021) → checked by the
  vision pass.
- "Open excavations must be barricaded" (IRC:SP:55) → checked by the vision pass.

Every finding carries the rule's reference, so an engineer can look it up and disagree if they wish. Severity and
priority follow the method in IRC:SP:88-2019, the Indian road safety audit manual: *Essential / Highly desirable /
Desirable / Optional*.

## Who signs it

The software writes a **draft**. A certified road safety auditor opens the review screen, looks at each finding with
its photo, and accepts, changes or rejects it, writing why. They add what the camera missed. The report is then
re-issued with their name, date and the list of what they rejected, so an engineer reading it later knows which lines
a person stood behind. Until that happens, every page says DRAFT.

## What it is honest about

- If the camera could not see something (lane markings during a footpath walk, lighting during the day), the report says
  **not assessed**, never "OK".
- Items marked **needs field verification** are the tool's best reading but should be confirmed on site (a sign may be
  just outside the picture).
- Measurements from a single camera are good to about 15 cm within 20 m of the camera when the camera height is known.
- It is a **screening tool**. The IRC:SP:88 manual requires a certified auditor to sign an audit; this tool gives that
  auditor a complete, evidenced draft in minutes instead of days.

## What it cannot do yet

- Measure lighting in lux, retro-reflectivity of signs, or skid resistance (instruments needed).
- Fetch crash data itself: you give it the police / iRAD export as a spreadsheet and it does the black-spot test; there is no live link.
- Replace a night walk: night footage is analysed, but a night visit is still part of a full audit.

## Where it has been used

Five smart-glasses footpath walks in Gurugram (Nov 2026, about 940 m) produced 100+ findings: open trench with exposed
cable, open drain gaps, trucks and two-wheelers parked on the footpath, trees and poles in the walkway, broken pavers,
a signalised junction with no zebra or pedestrian signal, missing crossings at side roads. All were confirmed against the
footage frame by frame.

## Who is behind it

Built for Crashfree India's Right to Walk programme. The code is open in the repository; the rule base is a readable
YAML file so transport engineers can review and extend it without programming.
