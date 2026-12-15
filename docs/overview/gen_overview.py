# generates cfi-road-auditor-overview.html (CFI house style, PRD skeleton page plan)
import html
FOOT = '<div class="foot"><span>{{FOOTER_PREFIX}}CFI Road Auditor overview v0.4</span><span class="pno"></span></div>'
TOP = '<div class="top">{{BRAND}}<span><b>CFI Road Auditor</b> · Product overview</span></div>'

def roadmap_svg():
    W, H = 195, 108
    xs_top = [0, 235, 470, 705]
    steps = [("0", "Install", "Python, ffmpeg, pip", "docs/SETUP.md"),
             ("1", "Detectors", "Shipped: potholes, signs", "data/models/"),
             ("2", "Record", "Walk or drive, 1080p", "Recording guidance"),
             ("3", "Position", "GPX logger or DJI SRT", "Optional, adds map pins"),
             ("4", "Settings", "Road class, speed, height", "--road-class, --camera-height"),
             ("5", "Run", "cfi-audit or the web page", "2-4 min per 3-min video"),
             ("6", "Review", "Auditor accepts / rejects", "audit_register.xlsx"),
             ("7", "Issue", "PDF, KML, DXF to agency", "IRC:SP:88 response report")]
    out = ['<svg viewBox="0 0 900 276" role="img" aria-label="Setup roadmap">',
           '<defs><marker id="ar2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#4A35FF"/></marker></defs>']
    pos = [(x, 6) for x in xs_top] + [(x, 160) for x in reversed(xs_top)]
    for i, ((n, t, l1, l2), (x, y)) in enumerate(zip(steps, pos)):
        last = i == len(steps) - 1
        fill = "#4A35FF" if last else "#fff"
        out.append(f'<rect x="{x}" y="{y}" width="{W}" height="{H}" rx="12" fill="{fill}" stroke="#C8C0FF"/>')
        out.append(f'<circle cx="{x+28}" cy="{y+30}" r="16" fill="{"#fff" if last else "#4A35FF"}"/><text x="{x+28}" y="{y+35.5}" text-anchor="middle" class="h" font-size="14" fill="{"#4A35FF" if last else "#fff"}">{n}</text>')
        out.append(f'<text x="{x+54}" y="{y+36}" class="h" font-size="16.5" fill="{"#fff" if last else "#1a1c1c"}">{html.escape(t)}</text>')
        out.append(f'<text x="{x+16}" y="{y+68}" font-size="14" fill="{"#fff" if last else "#1a1c1c"}">{html.escape(l1)}</text>')
        out.append(f'<text x="{x+16}" y="{y+91}" font-size="12.5" fill="{"#E4E0FF" if last else "#777589"}">{html.escape(l2)}</text>')
    out.append('<g stroke="#4A35FF" stroke-width="2.2" fill="none"><path d="M195,60 L231,60" marker-end="url(#ar2)"/><path d="M430,60 L466,60" marker-end="url(#ar2)"/><path d="M665,60 L701,60" marker-end="url(#ar2)"/><path d="M802,114 L802,156" marker-end="url(#ar2)"/><path d="M705,214 L669,214" marker-end="url(#ar2)"/><path d="M470,214 L434,214" marker-end="url(#ar2)"/><path d="M235,214 L199,214" marker-end="url(#ar2)"/></g></svg>')
    return "\n".join(out)

def lifecycle_svg():
    W, H = 201, 168
    xs = [0, 233, 466, 699]
    steps = [("STEP 1", "Frame", "1 frame per second,", "time and chainage", "Camera pitch and", "scale calibrated"),
             ("STEP 2", "Detection", "YOLO, classical BEV,", "vision checklist", "Box, class, confidence,", "ground position"),
             ("STEP 3", "Asset", "Same object across", "frames becomes one", "Chainage, side, size,", "attributes, best frame"),
             ("STEP 4", "Segment", "50 m slices with", "metrics and flags", "Footpath width, counts,", "night, land use"),
             ("STEP 5", "Rule", "113 YAML checks,", "gated by capability", "Fires, compliant,", "not assessed, n/a"),
             ("STEP 6", "Finding", "ID, clause, risk,", "evidence frame", "Nearby repeats merge", "into one run"),
             ("STEP 7", "Register", "PDF, XLSX, KML,", "DXF, GeoJSON", "Auditor marks accept,", "modify or reject")]
    pos = [(x, 80) for x in xs] + [(x, 320) for x in reversed(xs)]
    out = ['<svg viewBox="0 0 900 600" role="img" aria-label="Life of a finding">',
           '<defs><marker id="ar3" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#4A35FF"/></marker>',
           '<marker id="ar4" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#F57C00"/></marker>',
           '<marker id="ar6" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#00AA44"/></marker></defs>']
    for i, ((k, t, a1, a2, b1, b2), (x, y)) in enumerate(zip(steps, pos)):
        key = i == 6
        fill = "#4A35FF" if key else ("#F3F1FF" if i >= 4 else "#fff")
        out.append(f'<rect x="{x}" y="{y}" width="{W}" height="{H}" rx="12" fill="{fill}" stroke="#C8C0FF"/>')
        out.append(f'<text x="{x+16}" y="{y+26}" class="h" font-size="13" fill="{"#E4E0FF" if key else "#4A35FF"}">{k}</text>')
        out.append(f'<text x="{x+16}" y="{y+52}" class="h" font-size="17.5" fill="{"#fff" if key else "#1a1c1c"}">{t}</text>')
        out.append(f'<text x="{x+16}" y="{y+76}" font-size="14" fill="{"#E4E0FF" if key else "#777589"}">{html.escape(a1)}</text>')
        out.append(f'<text x="{x+16}" y="{y+95}" font-size="14" fill="{"#E4E0FF" if key else "#777589"}">{html.escape(a2)}</text>')
        out.append(f'<text x="{x+16}" y="{y+122}" font-size="14" fill="{"#fff" if key else "#1a1c1c"}">{html.escape(b1)}</text>')
        out.append(f'<text x="{x+16}" y="{y+141}" font-size="14" fill="{"#fff" if key else "#1a1c1c"}">{html.escape(b2)}</text>')
    # outcome box
    x, y = 0, 320
    out.append(f'<rect x="{x}" y="{y}" width="{W}" height="{H}" rx="12" fill="#E3F6EA" stroke="#9EDCB4"/>')
    out.append(f'<text x="16" y="{y+26}" class="h" font-size="13" fill="#00AA44">OUTCOME</text><text x="16" y="{y+52}" class="h" font-size="17.5" fill="#00AA44">Closed</text>')
    for j, ln in enumerate(["Agency records action", "and closure date; a", "re-survey confirms it.", "JSON keeps the trail."]):
        out.append(f'<text x="16" y="{y+80+19*j}" font-size="14" fill="#1a1c1c">{ln}</text>')
    out.append('<g stroke="#4A35FF" stroke-width="2.2" fill="none"><path d="M201,164 L229,164" marker-end="url(#ar3)"/><path d="M434,164 L462,164" marker-end="url(#ar3)"/><path d="M667,164 L695,164" marker-end="url(#ar3)"/><path d="M800,248 L800,316" marker-end="url(#ar3)"/><path d="M699,404 L671,404" marker-end="url(#ar3)"/><path d="M466,404 L438,404" marker-end="url(#ar3)"/><path d="M233,404 L205,404" marker-end="url(#ar3)"/></g>')
    out.append('<path d="M566,320 L566,252" stroke="#F57C00" stroke-width="2.2" stroke-dasharray="6 5" fill="none" marker-end="url(#ar4)"/>')
    out.append('<text x="576" y="278" font-size="13" class="h" fill="#F57C00">rejected by the auditor</text><text x="576" y="296" font-size="12.5" fill="#F57C00">feeds the next tuning round</text>')
    out.append('<rect x="466" y="0" width="434" height="54" rx="10" fill="#E3F6EA" stroke="#9EDCB4"/><text x="482" y="22" class="h" font-size="14" fill="#00AA44">Vision checklist · live Claude pass or reviewed JSON</text><text x="482" y="42" font-size="13" fill="#1a1c1c">footpath width, kerb ramps, tactile paving, obstructions, drains, trenches</text>')
    out.append('<path d="M566,54 L566,76" stroke="#00AA44" stroke-width="2.2" fill="none" marker-end="url(#ar6)"/>')
    out.append('<text x="0" y="22" class="h" font-size="13" fill="#777589">Example from a real walk (survey 1)</text><text x="0" y="44" font-size="13" fill="#1a1c1c">136 frames · 37 assets · 4 segments · 22 findings</text>')
    out.append('<rect x="0" y="512" width="900" height="84" rx="10" fill="#F8F7FF" stroke="#EDEEF2"/><text x="16" y="538" class="h" font-size="14" fill="#4A35FF">What a finding always carries</text>')
    out.append('<text x="16" y="562" font-size="13.5" fill="#1a1c1c">ID CFI-RSA-00+056-PED-07 · rule and clause · what was seen · chainage and side · severity x likelihood = risk · priority · users affected</text>')
    out.append('<text x="16" y="584" font-size="13.5" fill="#1a1c1c">recommendation · responsible agency · confidence · tags (needs field verification, window beyond survey) · annotated frame</text></svg>')
    return "\n".join(out)

decision_svg = '''<svg viewBox="0 0 900 368" role="img" aria-label="When a finding is written">
<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#4A35FF"/></marker>
<marker id="arg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#777589"/></marker></defs>
<g>
<rect x="0" y="6" width="250" height="62" rx="10" fill="#F3F1FF" stroke="#C8C0FF"/><text x="16" y="31" class="h" font-size="15" fill="#4A35FF">Rule applies · WHERE</text><text x="16" y="52" font-size="12.5" fill="#1a1c1c">this road class, terrain, survey mode</text>
<rect x="0" y="80" width="250" height="62" rx="10" fill="#F3F1FF" stroke="#C8C0FF"/><text x="16" y="105" class="h" font-size="15" fill="#4A35FF">Capability · CAN WE SEE IT</text><text x="16" y="126" font-size="12.5" fill="#1a1c1c">a loaded detector or the vision pass</text>
<rect x="0" y="154" width="250" height="62" rx="10" fill="#F3F1FF" stroke="#C8C0FF"/><text x="16" y="179" class="h" font-size="15" fill="#4A35FF">Observation · WHAT</text><text x="16" y="200" font-size="12.5" fill="#1a1c1c">asset or segment metric above min. confidence</text>
<rect x="0" y="228" width="250" height="62" rx="10" fill="#F3F1FF" stroke="#C8C0FF"/><text x="16" y="253" class="h" font-size="15" fill="#4A35FF">Threshold · THE CLAUSE</text><text x="16" y="274" font-size="12.5" fill="#1a1c1c">e.g. clear width &lt; 1.8 m (IRC:103 Cl. 6.1)</text>
</g>
<path d="M250,37 C300,37 300,148 340,148" fill="none" stroke="#4A35FF" stroke-width="2" marker-end="url(#ar)"/><path d="M250,111 C300,111 300,148 340,148" fill="none" stroke="#4A35FF" stroke-width="2"/><path d="M250,185 C300,185 300,148 340,148" fill="none" stroke="#4A35FF" stroke-width="2"/><path d="M250,259 C300,259 300,148 340,148" fill="none" stroke="#4A35FF" stroke-width="2"/>
<rect x="342" y="98" width="196" height="100" rx="14" fill="#4A35FF"/><text x="440" y="136" text-anchor="middle" class="h" font-size="16" fill="#fff">All four hold?</text><text x="440" y="158" text-anchor="middle" font-size="12.5" fill="#E4E0FF">checked by the rule engine</text><text x="440" y="176" text-anchor="middle" font-size="12.5" fill="#E4E0FF">for every rule, every asset</text>
<path d="M538,128 L600,128" stroke="#00AA44" stroke-width="2.4" marker-end="url(#ar)" fill="none"/>
<rect x="604" y="98" width="296" height="60" rx="10" fill="#E3F6EA" stroke="#9EDCB4"/><text x="620" y="123" class="h" font-size="14" fill="#00AA44">Yes: a finding is written</text><text x="620" y="144" font-size="12.5" fill="#1a1c1c">with ID, clause, risk, agency and photo</text>
<path d="M538,170 L600,186" stroke="#777589" stroke-width="2" marker-end="url(#arg)" fill="none"/>
<rect x="604" y="168" width="296" height="60" rx="10" fill="#fff" stroke="#EDEEF2"/><text x="620" y="193" class="h" font-size="14" fill="#777589">No: compliant, or "not assessed"</text><text x="620" y="214" font-size="12.5" fill="#1a1c1c">no silent pass if the camera could not see</text>
<rect x="342" y="246" width="558" height="118" rx="10" fill="#F8F7FF" stroke="#EDEEF2"/><text x="358" y="270" class="h" font-size="13" fill="#4A35FF">Two special rules</text>
<text x="358" y="292" font-size="12.5" fill="#1a1c1c">"Needs field verification": a missing crossing or sign may be just outside the picture;</text>
<text x="358" y="309" font-size="12.5" fill="#1a1c1c">the finding stays, tagged, and the auditor confirms it on site.</text>
<text x="358" y="333" font-size="12.5" fill="#1a1c1c">"Window beyond survey": if the rule looks 200 m upstream and the walk started 50 m ago,</text>
<text x="358" y="350" font-size="12.5" fill="#1a1c1c">the finding says so and its confidence is capped at 0.55.</text>
</svg>'''

arch_svg = '''<svg viewBox="0 0 900 300" role="img" aria-label="Architecture">
<defs><marker id="ar5" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#4A35FF"/></marker></defs>
<g font-size="12">
<text x="0" y="14" class="h" font-size="11.5" fill="#777589">WHO USES IT</text>
<rect x="0" y="24" width="200" height="58" rx="10" fill="#fff" stroke="#C8C0FF"/><text x="14" y="47" class="h" font-size="13.5">Web page</text><text x="14" y="68" fill="#777589">upload, Walk / Drive, download</text>
<rect x="0" y="94" width="200" height="58" rx="10" fill="#fff" stroke="#C8C0FF"/><text x="14" y="117" class="h" font-size="13.5">Command line</text><text x="14" y="138" fill="#777589">cfi-audit · cfi-batch · corridor</text>
<rect x="0" y="164" width="200" height="58" rx="10" fill="#fff" stroke="#C8C0FF"/><text x="14" y="187" class="h" font-size="13.5">Other systems</text><text x="14" y="208" fill="#777589">REST API, JSON report</text>
<text x="262" y="14" class="h" font-size="11.5" fill="#777589">THE PIPELINE (Python package)</text>
<rect x="262" y="24" width="356" height="198" rx="14" fill="#F3F1FF" stroke="#C8C0FF"/>
<text x="280" y="50" class="h" font-size="14.5" fill="#4A35FF">Python 3.10+ · OpenCV · Ultralytics · FastAPI</text>
<rect x="280" y="64" width="320" height="48" rx="8" fill="#fff" stroke="#EDEEF2"/><text x="294" y="85" class="h" font-size="12.5">Ingest and geometry</text><text x="294" y="103" fill="#777589">ffmpeg frames · GPS · calibration · ground plane</text>
<rect x="280" y="122" width="320" height="86" rx="8" fill="#fff" stroke="#EDEEF2"/><text x="294" y="143" class="h" font-size="12.5">Perception → road model → rules → reports</text>
<text x="294" y="163" fill="#777589">YOLO + classical detectors + vision checklist · fusion</text><text x="294" y="181" fill="#777589">50 m segments · 113-rule engine · IRC:SP:88 roll-up</text><text x="294" y="199" fill="#777589">PDF, HTML, XLSX, GeoJSON, KML, DXF, photos</text>
<text x="680" y="14" class="h" font-size="11.5" fill="#777589">DATA</text>
<rect x="680" y="24" width="220" height="92" rx="10" fill="#fff" stroke="#C8C0FF"/><text x="694" y="47" class="h" font-size="13.5">Rule base</text><text x="694" y="68" fill="#777589">irc_rules.yaml (113 rules) and</text><text x="694" y="86" fill="#777589">the 66-item IRC:SP:88 checklist;</text><text x="694" y="104" fill="#777589">readable, versioned, no code</text>
<rect x="680" y="130" width="220" height="92" rx="10" fill="#fff" stroke="#C8C0FF"/><text x="694" y="153" class="h" font-size="13.5">Models and reviews</text><text x="694" y="174" fill="#777589">cfi_damage.pt, cfi_signs.pt, COCO</text><text x="694" y="192" fill="#777589">weights; reviewed frame checklists</text><text x="694" y="210" fill="#777589">for five Gurugram walks</text>
</g>
<g stroke="#4A35FF" stroke-width="2" fill="none"><path d="M200,53 L258,88" marker-end="url(#ar5)"/><path d="M200,123 L258,123" marker-end="url(#ar5)"/><path d="M200,193 L258,158" marker-end="url(#ar5)"/><path d="M618,90 L676,70" marker-end="url(#ar5)"/><path d="M618,160 L676,176" marker-end="url(#ar5)"/></g>
<g font-size="12">
<text x="0" y="252" class="h" font-size="11.5" fill="#777589">NOT BUILT YET</text>
<rect x="0" y="262" width="210" height="34" rx="8" fill="#fff" stroke="#C8C0FF"/><text x="14" y="284" fill="#777589">Auditor review screen</text>
<rect x="230" y="262" width="210" height="34" rx="8" fill="#fff" stroke="#B3B3B3" stroke-dasharray="5 4"/><text x="244" y="284" fill="#777589">Crash data (iRAD / eDAR) link</text>
<rect x="460" y="262" width="210" height="34" rx="8" fill="#fff" stroke="#B3B3B3" stroke-dasharray="5 4"/><text x="474" y="284" fill="#777589">Authority dashboard, logins</text>
<rect x="690" y="262" width="210" height="34" rx="8" fill="#fff" stroke="#B3B3B3" stroke-dasharray="5 4"/><text x="704" y="284" fill="#777589">Footpath segmentation model</text>
</g></svg>'''

P = []
P.append(f'''<div class="page">{TOP}
<div class="hero">
<div class="eyebrow">Product overview · Version 0.3 · 15 December 2026</div>
<h1>CFI Road Auditor: a road safety audit from a walk with a camera,<br><span class="accent">against the Indian rulebook.</span></h1>
<p class="lead">Record a footpath or a road with a phone, dash-cam or smart glasses. The tool finds what breaks an Indian standard, numbers each problem, shows it on the photo, scores the risk and names the agency that owns the fix. Auditors get a complete draft in minutes; officials and citizens get evidence they can act on.</p>
<div class="meta">
<div><b>Status</b>Working end to end; tested on five Gurugram footpath walks; not yet piloted with an authority.</div>
<div><b>Written for</b>The Right to Walk team, partner engineers, officials and funders new to the tool.</div>
<div><b>Companion</b>The repository docs: OVERVIEW (plain language), SETUP, USER_GUIDE, RULES, EVALUATION.</div>
</div></div>
<section>
<h2><span class="n">1</span>The problem</h2>
<p class="sub">People on foot die on Indian roads in large numbers, and the audits that would catch the causes are slow, rare and hard to read.</p>
<div class="grid3">
<div class="stat"><div class="num red">1,68,491</div><div class="lbl">road deaths in India in 2022, as stated by MoRTH</div></div>
<div class="stat"><div class="num red">32,825</div><div class="lbl">of them pedestrians (about one in five), 2022</div></div>
<div class="stat"><div class="num">109</div><div class="lbl">checks from 42 Indian references in this tool, Dec 2026</div></div>
</div>
<div class="source">Deaths: MoRTH, "Road Accidents in India 2022", as reported in the press summary of the report; second-hand, check against the original tables before external use. Rule count: this repository, counted from the rule file.</div>
<h3 style="margin-top:4mm">Why it stalls today</h3>
<ul class="tight">
<li><b>Audits are manual and scarce.</b> IRC:SP:88 asks for a certified auditor, a day walk, a night walk and a written register per stretch; few cities have the people to cover their footpaths.</li>
<li><b>Findings are not tied to a clause.</b> Complaints say "footpath is bad"; engineers need "clear width 1.05 m against 1.8 m, IRC:103 Cl. 6.1.1".</li>
<li><b>Evidence is hard to read.</b> A folder of photos does not say which problem is where, how serious it is, or who must fix it.</li>
<li><b>Footpaths get less rigour than carriageways.</b> Most tools and checklists are written from the driver's seat.</li>
</ul>
</section>
<section>
<h2><span class="n">2</span>What it changes</h2>
<div class="grid4">
<div class="card lite"><div class="k">SPEED</div><h4>Minutes, not days</h4><p>A three-minute walk video becomes a full register, report and map in two to four minutes on a laptop.</p></div>
<div class="card lite"><div class="k">RIGOUR</div><h4>Every finding cites a clause</h4><p>113 rules carry the IRC / MoRTH / accessibility reference, threshold, severity and the agency that owns the fix.</p></div>
<div class="card lite"><div class="k">CLARITY</div><h4>The photo shows the problem</h4><p>Each evidence picture is a pair: the original, and the same frame with numbered, colour-coded boxes and a legend.</p></div>
<div class="card lite"><div class="k">HONESTY</div><h4>"Not assessed" is a real answer</h4><p>What the camera could not see is reported as not assessed, never passed; uncertain findings are tagged for the site visit.</p></div>
</div>
</section>
{FOOT}</div>''')

P.append(f'''<div class="page">{TOP}
<section class="first">
<h2><span class="n">3</span>Principles</h2>
<div class="grid3">
<div class="card"><h4><span class="num-badge">1</span>The standard is the spec</h4><p>A rule is a sentence from IRC:103, IRC:35, IRC:SP:88 or the Harmonised Guidelines turned into a check; the clause travels with the finding.</p></div>
<div class="card"><h4><span class="num-badge">2</span>Pedestrians first</h4><p>39 of 113 rules are pedestrian rules; the walk mode treats the footpath as the subject, not the margin of the road.</p></div>
<div class="card"><h4><span class="num-badge">3</span>Say what you cannot see</h4><p>The engine knows which detectors are loaded; a rule it cannot observe returns "not assessed" rather than a false pass.</p></div>
<div class="card"><h4><span class="num-badge">4</span>Evidence for every line</h4><p>No finding without a frame, a chainage and, where the picture allows, a box; nearby repeats merge into one run.</p></div>
<div class="card"><h4><span class="num-badge">5</span>The auditor signs</h4><p>The register has accept / modify / reject columns; IRC:SP:88 still requires a certified auditor and a site visit.</p></div>
<div class="card"><h4><span class="num-badge">6</span>Rules are data, not code</h4><p>The rule base is a readable YAML file; a transport engineer can review or add a rule without touching Python.</p></div>
</div>
</section>
<section>
<h2><span class="n">4</span>Eight ideas behind the tool</h2>
<div class="grid4">
<div class="card"><div class="k">CHAINAGE</div><p>Metres from the survey start. Every finding has one ("Ch. 56 m") so it can be found on site.</p></div>
<div class="card"><div class="k">ASSET</div><p>A thing found and placed: a zebra, a tree in the footpath, a pothole, a kerb ramp; with side, size, confidence.</p></div>
<div class="card"><div class="k">SEGMENT</div><p>A 50 m slice with measured values (footpath width, pedestrians per frame) and flags (night, shops).</p></div>
<div class="card"><div class="k">RULE</div><p>One check against one clause: threshold, who is affected, the fix, the agency. 113 rules, 17 categories.</p></div>
<div class="card"><div class="k">FINDING</div><p>A rule that fired at a place, with its frame. ID CFI-RSA-00+056-PED-07 = km+metre, category, serial.</p></div>
<div class="card"><div class="k">RISK AND PRIORITY</div><p>Severity x likelihood on the IRC:SP:88 4x4 matrix: 16, 10, 5 or 2 = Essential, Highly desirable, Desirable, Optional.</p></div>
<div class="card"><div class="k">SURVEY MODE</div><p>"Drive": camera on a vehicle. "Walk": camera at eye level on the footpath. The mode decides what can be measured.</p></div>
<div class="card"><div class="k">VISION CHECKLIST</div><p>A per-frame questionnaire (ramps, tactile, obstructions, drains) answered by Claude live or by a reviewer as JSON.</p></div>
</div>
</section>
<section>
<h2><span class="n">4a</span>When a finding is written</h2>
{decision_svg}
</section>
{FOOT}</div>''')

P.append(f'''<div class="page">{TOP}
<section class="first">
<h2><span class="n">5</span>Setting it up, once</h2>
<p class="sub">What a team does from a clean laptop to an issued audit, in order.</p>
{roadmap_svg()}
</section>
<section style="margin-top:5mm">
<table style="font-size:8.5pt">
<tr><th style="width:15%">Step</th><th style="width:40%">What you do</th><th>Rule worth knowing</th></tr>
<tr><td><b>Install</b></td><td>Clone the repository, create a Python environment, <code>pip install -e ".[ml,api,vlm,dev]"</code>, run the 41 tests.</td><td>ffmpeg must be on the machine; a GPU is optional (CPU does a 3-minute video in 2-4 minutes).</td></tr>
<tr><td><b>Detectors</b></td><td>The trained pothole and sign models ship in the repository; add the public COCO weights for vehicles, people, animals.</td><td>What is loaded decides what can be assessed; the report lists the capability set it ran with.</td></tr>
<tr><td><b>Record</b></td><td>Walk: glasses or phone at eye level, tilted 10-15 degrees down. Drive: dash mount, about 1.3 m above the road.</td><td>Walk both sides and once after dark; each walk sees only the footpath under the camera.</td></tr>
<tr><td><b>Position</b></td><td>Run a GPX logger app (1 Hz) or use a camera that embeds GPS (DJI writes a SRT file that is read automatically).</td><td>Without GPS the tool still works, using walking or driving speed for chainage; map pins are then approximate.</td></tr>
<tr><td><b>Settings</b></td><td>Road class (sets the IRC thresholds), posted speed, camera height, survey mode, title and location.</td><td>A measured camera height is the single biggest accuracy lever for widths.</td></tr>
<tr><td><b>Run</b></td><td><code>cfi-audit video.MOV --mode walk ...</code>, or upload on the web page; several videos with <code>cfi-batch</code>.</td><td>Add <code>--vlm</code> (API key) or <code>--vlm-cache</code> (reviewed JSON) for footpath accessibility rules.</td></tr>
<tr><td><b>Review</b></td><td>The auditor opens the Excel register, checks each finding against the photo pair or on site, fills accept / modify / reject.</td><td>Tags "needs field verification" and "window beyond survey" mark the lines that must be confirmed on site.</td></tr>
<tr><td><b>Issue</b></td><td>Send the PDF, the register and the KML to the owning agencies; re-survey after works and re-run to confirm closure.</td><td>The JSON file is the machine record: every measurement, rule version and calibration is inside.</td></tr>
</table>
</section>
{FOOT}</div>''')

P.append(f'''<div class="page">{TOP}
<section class="first">
<h2><span class="n">6</span>The life of a finding</h2>
<p class="sub">From one video frame to a closed defect. The numbers at top left are from a real Gurugram walk; the ID is a real one.</p>
{lifecycle_svg()}
<div class="figcap">White boxes: perception. Lavender: the rule engine. Indigo: the register the auditor works in. Green: outside input and the closed state. The orange dashed arrow is the auditor's rejection, which trains the next round.</div>
</section>
<section style="margin-top:4mm">
<div class="grid2">
<div class="card"><h3>What moves a finding forward</h3><ul class="tight small"><li>An asset seen in two or more frames gains confidence; a single-frame pothole in walk mode is capped at 0.45.</li><li>Boolean attributes (marked, barricaded, covered, working) are voted across frames; one "no" wins for safety flags.</li><li>Point findings of one rule within 3 m on the same side merge into one run with up to four evidence frames.</li><li>IDs are assigned only after merging, so the register has no gaps or duplicates.</li></ul></div>
<div class="card"><h3>Where each reader works</h3><ul class="tight small"><li>PDF: summary, chainage strip, photo pairs, one sheet per finding, action plan by agency.</li><li>Excel register: one row per finding, with client response, action taken and closure date columns.</li><li>KML / GeoJSON: pins for field teams and the municipal GIS; DXF: strip plan for design consultants.</li><li>HTML: the same report for sharing by link; JSON: the full machine record.</li></ul></div>
</div>
</section>
{FOOT}</div>''')

P.append(f'''<div class="page">{TOP}
<section class="first">
<h2><span class="n">7</span>Modules</h2>
<p class="sub">Honest scope as of this version. "Partly" means it works with limits named in the row.</p>
<table style="font-size:8.5pt">
<tr><th style="width:21%">Module</th><th>What it does today</th><th style="width:13%">Status</th></tr>
<tr><td><b>Media ingest</b></td><td>Any video or photo ffmpeg opens; one frame per second (configurable); frames re-used across runs.</td><td><span class="chip c-built">Built</span></td></tr>
<tr><td><b>GPS</b></td><td>GPX, CSV, NMEA, DJI SRT, QuickTime, GoPro GPMF; smoothing, alignment check, chainage, speed, curvature, gradient.</td><td><span class="chip c-built">Built</span></td></tr>
<tr><td><b>Camera calibration</b></td><td>Focal length from EXIF or device table; pitch from the vanishing point (98 % within 0.5 degrees on synthetic scenes); scale from zebra stripes or the measured height.</td><td><span class="chip c-built">Built</span></td></tr>
<tr><td><b>Markings and geometry</b></td><td>Lane / edge / centre lines, lane and carriageway width, zebra and stop line geometry, humps, painted kerbs (drive mode).</td><td><span class="chip c-built">Built</span></td></tr>
<tr><td><b>Potholes and surface</b></td><td>Trained YOLOv8n (precision 0.71, recall 0.68 on 60 real images) fused with a classical detector across frames; cracks not yet.</td><td><span class="chip c-partly">Partly</span></td></tr>
<tr><td><b>Signs and signals</b></td><td>Colour / shape detector, COCO stop sign, prototype Indian sign model (21 classes, small training set); mounting height and offset in drive mode.</td><td><span class="chip c-partly">Partly</span></td></tr>
<tr><td><b>Vision checklist</b></td><td>Schema v2: footpath accessibility, kerb ramps, obstruction kinds, crossings, drains, trenches, bus stops, land use. Live via Claude or replayed from reviewed JSON.</td><td><span class="chip c-built">Built</span></td></tr>
<tr><td><b>Walk mode</b></td><td>Footpath under the camera measured; footpath defects, obstructions, ramps, tactile, drains; 20 carriageway rules reported as needing a drive survey.</td><td><span class="chip c-built">Built</span></td></tr>
<tr><td><b>Rule engine</b></td><td>113 rules, 12 check types, thresholds by class / terrain / land use, capability gating, window-beyond-survey note, near-merge.</td><td><span class="chip c-built">Built</span></td></tr>
<tr><td><b>IRC:SP:88 roll-up and risk</b></td><td>66-item Stage-5 checklist with manual items marked; 4x4 risk matrix; indicative score and star bands by road user.</td><td><span class="chip c-built">Built</span></td></tr>
<tr><td><b>Reports</b></td><td>PDF, HTML, Excel, CSV, GeoJSON, KML, DXF, JSON; annotated photo pairs; chainage strip chart; batch index and corridor summary.</td><td><span class="chip c-built">Built</span></td></tr>
<tr><td><b>Web app and API</b></td><td>Upload page with Walk / Drive, job queue, downloads, rule list endpoint; single process, no login.</td><td><span class="chip c-partly">Partly</span></td></tr>
<tr><td><b>Evaluation harness</b></td><td>Synthetic scenes with exact ground truth (n = 60) and a 600 m synthetic corridor; precision, recall and measurement error per asset.</td><td><span class="chip c-built">Built</span></td></tr>
<tr><td><b>Auditor review step</b></td><td>Browser screen and CSV / JSON route: accept, modify, reject or add per finding; re-score; re-issue with name, date, revision and the rejected list. No user accounts yet.</td><td><span class="chip c-built">Built</span></td></tr>
<tr><td><b>Night lighting in lux, retro-reflectivity, skid</b></td><td>Need instruments; the tool reports luminance proxies only and marks these items manual.</td><td><span class="chip c-not">Not built</span></td></tr>
<tr><td><b>Crash data and dashboards</b></td><td>Crash CSV import with the MoRTH 500 m / 3-year black-spot test and four crash-history rules is built; the live iRAD / eDAR link and the authority dashboard with logins are not.</td><td><span class="chip c-partly">Partly</span></td></tr>
</table>
</section>
{FOOT}</div>''')

P.append(f'''<div class="page">{TOP}
<section class="first">
<h2><span class="n">8</span>Rules the tool holds itself to</h2>
<div class="grid3" style="margin-top:2.5mm">
<div class="card"><h4>Never pass what it could not see</h4><p>If no detector or vision pass can observe a rule's subject, the compliance matrix says "not assessed" with the reason.</p></div>
<div class="card"><h4>Mode decides the claims</h4><p>From a footpath camera the tool does not claim lane widths, sign heights or clear zones; those 20 rules say "needs a drive survey".</p></div>
<div class="card"><h4>Confidence is visible</h4><p>Every finding shows the tool's confidence; below 0.5 it is tagged low confidence and ranked after the rest.</p></div>
<div class="card"><h4>Absence needs a window that was seen</h4><p>"No crossing within 50 m" is only asserted for ground the camera covered; otherwise the finding says what was not seen.</p></div>
<div class="card"><h4>Measurements carry their limits</h4><p>Widths are good to about 15 cm within 20 m when the camera height is known; the methodology page states this with the run's calibration.</p></div>
<div class="card"><h4>Downloaded footage stays private</h4><p>Videos and frames stay on the machine that runs the audit; only the vision pass sends sampled frames to the model API, and only when enabled.</p></div>
</div>
</section>
<section>
<h2><span class="n">9</span>How it is built</h2>
{arch_svg}
</section>
<section style="margin-top:4mm">
<div class="band">
<h3>Quality, today</h3>
<div class="cols3" style="margin-top:2mm">
<div><h4>Tests</h4><ul><li>41 automated tests: rule base integrity, engine behaviours, perception, vision conversion, reports, auditor review, crash records.</li></ul></div>
<div><h4>Checked on every change</h4><ul><li>Synthetic harness (n = 60): zebra F1 0.96, stop line 1.00, hump 0.93, sign 0.93, lane width error 4 cm.</li></ul></div>
<div><h4>Written down</h4><ul><li>Architecture, evaluation, setup, user guide, rule catalogue, three research notes, two review reports.</li></ul></div>
</div>
</div>
</section>
<section>
<h2><span class="n">10</span>What this gives each of us</h2>
<div class="grid4" style="margin-top:2.5mm">
<div class="card lite"><div class="k">RIGHT TO WALK TEAM</div><p>A footpath walk becomes a clause-by-clause case file the same day, with photos that show the problem and the agency that owns it.</p></div>
<div class="card lite"><div class="k">CERTIFIED AUDITOR</div><p>A complete draft register with evidence; the site visit confirms instead of discovers, and the IRC:SP:88 response report is already laid out.</p></div>
<div class="card lite"><div class="k">MUNICIPAL ENGINEER</div><p>A work list by priority and chainage, pins for the field team, a DXF for the consultant, and a way to prove closure by re-survey.</p></div>
<div class="card lite"><div class="k">OFFICIAL OR FUNDER</div><p>Comparable scores across corridors and dates, from a method that cites the national standards and says what it did not check.</p></div>
</div>
</section>
{FOOT}</div>''')

P.append(f'''<div class="page">{TOP}
<section class="first">
<h2><span class="n">11</span>A worked example: one Gurugram footpath walk</h2>
<p class="sub">Survey 1, 6 November 2026, smart glasses, 168 m of footpath along the GMDA wall, walk mode with reviewed vision checklists. Output of the current version.</p>
<table style="font-size:8.5pt">
<tr><th style="width:22%">What the tool reported</th><th style="width:48%">Detail from the register</th><th>How it was checked</th></tr>
<tr><td><b>22 findings, score 6.2 / 10</b></td><td>2 critical, 13 high, 6 medium, 1 low; 18 pedestrian, 2 drainage, 2 public transport. 33 rules assessed, 74 not assessed (most need a drive survey or an instrument).</td><td>Every finding opened against its photo pair; frame-by-frame review of the footage.</td></tr>
<tr><td><b>Open drain gaps</b></td><td>DRN-001 at Ch. 51 m and 131 m: uncovered channel between footpath edge and kerb; critical, Essential.</td><td>Visible in frames 29 and 118; matches the reviewer's note.</td></tr>
<tr><td><b>Footpath ends without kerb ramp</b></td><td>PED-015 at Ch. 56 m and 96 m; high, tagged "needs field verification" (a ramp may lie outside the frame).</td><td>Confirmed on the footage: step down to the carriageway at both points.</td></tr>
<tr><td><b>Trees and poles in the clear width</b></td><td>PED-012 seven times: tree trunks mid-footpath, pole at Ch. 26 m, hoardings nailed to trees; PED-002 width 0.88-1.09 m against 1.8 m.</td><td>Tree pits and poles counted on the footage; widths within the stated 15 cm band.</td></tr>
<tr><td><b>Broken and sunken pavers</b></td><td>PED-011 five runs, phrased "surface defect at Ch. 70 m, right, located on the footpath | 2 instances between Ch. 70 and 72 m - sunken / broken paver patch".</td><td>Reviewer's frame notes; two adjacent defects merged into one run as designed.</td></tr>
<tr><td><b>Bus stop without a crossing</b></td><td>BUS-002 at Ch. 19 m; the 50 m upstream window starts before the survey, so the finding says "31 m before the survey start not seen" and confidence is capped.</td><td>This is the new window-beyond-survey behaviour, verified in a unit test and in this report.</td></tr>
</table>
<p class="small muted" style="margin-top:2mm">Across all five Gurugram walks (938 m, 138 findings): an open trench with an exposed cable and no barricade, trucks and two-wheelers on the footpath, a signalised junction with no zebra, stop line or pedestrian signal, side roads without crossings, footpaths buried under earth. Per-video counts are in docs/EVALUATION.md.</p>
</section>
<section style="margin-top:5mm">
<h2><span class="n">12</span>How we will know it works</h2>
<p class="sub">Measured today on synthetic ground truth; to be re-measured on auditor-marked real footage in the first pilot.</p>
<table style="font-size:8.5pt">
<tr><th style="width:26%">Metric</th><th style="width:22%">Today</th><th style="width:16%">Target</th><th>Why it matters</th></tr>
<tr><td><b>Painted asset detection (zebra, stop line, hump, sign)</b></td><td>F1 0.91-1.00, synthetic n = 60</td><td>>= 0.95 on real footage</td><td>These drive the crossing, junction and calming rules.</td></tr>
<tr><td><b>Lane width error</b></td><td>4 cm mean; 97 % within 15 cm</td><td>Within 15 cm</td><td>Width rules fire on 10-20 cm margins.</td></tr>
<tr><td><b>Pothole detection (real images)</b></td><td>Precision 0.71, recall 0.68, single frame</td><td>Register precision >= 0.9 after multi-frame fusion</td><td>False potholes waste a field team's day.</td></tr>
<tr><td><b>Finding precision on real walks</b></td><td>Reviewed frame by frame on five walks; not yet scored by an independent auditor</td><td>>= 98 % per rule, register recall >= 95 %</td><td>The bar for an authority to rely on the draft.</td></tr>
<tr><td><b>Time per 3-minute video</b></td><td>2-4 minutes on a laptop CPU</td><td>Under 1 minute on a GPU server</td><td>Same-day case files for a campaign.</td></tr>
</table>
</section>
{FOOT}</div>''')

P.append(f'''<div class="page">{TOP}
<section class="first">
<h2><span class="n">13</span>Status and roadmap</h2>
<div class="grid3" style="margin-top:2.5mm">
<div class="card"><div class="k" style="color:var(--green)">NOW · BUILT</div><ul class="tight small"><li>End-to-end pipeline, walk and drive modes, 113 rules, vision checklist v2, auditor review step, crash-record import.</li><li>Annotated photo pairs, chainage strip, eight export formats, batch and corridor runs.</li><li>Trained pothole detector; prototype sign detector; 41 tests; synthetic accuracy harness.</li></ul></div>
<div class="card"><div class="k" style="color:var(--orange)">NEXT · PROPOSED</div><ul class="tight small"><li>Pilot with a certified auditor: mark every finding on 5 corridors, score precision per rule, tune.</li><li>Run the review step with a certified auditor on the five Gurugram walks and score precision per rule.</li><li>Footpath segmentation model for width in metres without the vision pass; more Indian sign data.</li></ul></div>
<div class="card"><div class="k" style="color:var(--muted)">LATER · NEEDS AN AUTHORITY</div><ul class="tight small"><li>Crash-data link (iRAD / eDAR) for black-spot dossiers.</li><li>Authority dashboard with logins, closure tracking, corridor trends.</li><li>Hosted instance inside a municipal network with its own data policy.</li></ul></div>
</div>
<p class="small muted" style="margin-top:2mm">"Next" and "Later" are proposals for discussion, not commitments.</p>
</section>
<section>
<h2><span class="n">14</span>Risks and open decisions</h2>
<table>
<tr><th style="width:24%">Risk or decision</th><th style="width:44%">Why it matters</th><th>Current answer</th></tr>
<tr><td><b>Over-trust in a draft</b></td><td>An authority could treat the tool's register as an issued audit; IRC:SP:88 requires a certified auditor.</td><td>Every output says DRAFT until the built-in review step is run; the reviewed register carries the auditor's name, date, revision and rejected list.</td></tr>
<tr><td><b>Vision pass cost and privacy</b></td><td>The live checklist sends about 24 frames per video to the model API; faces and plates are in them.</td><td>Optional; reviewed JSON replays without any API call; blur-before-send is a proposed next step.</td></tr>
<tr><td><b>Sign model is a prototype</b></td><td>221 training images for 21 classes; it reads some text signs but misses many.</td><td>Colour / shape detector and COCO stop sign remain primary; sign rules show their confidence.</td></tr>
<tr><td><b>Licence of the detector library</b></td><td>Ultralytics YOLO is AGPL-3.0; a closed hosted service needs a commercial licence.</td><td>Open-source release avoids the issue; permissive alternatives are listed in the research note.</td></tr>
<tr><td><b>Who owns the rule base</b></td><td>Thresholds will be challenged by engineers; the file needs a named reviewer and a change log.</td><td>Decision needed: a CFI technical reviewer for irc_rules.yaml and a quarterly review.</td></tr>
</table>
</section>
<section>
<h2><span class="n">15</span>How to run and test</h2>
<div class="grid2" style="margin-top:2.5mm">
<div class="card"><h4>Run it</h4><p class="small"><code>git clone https://github.com/krishnajain-afk/Road-auditor.git</code> · <code>pip install -e ".[ml,api,vlm,dev]"</code> · <code>cfi-audit walk.MOV --mode walk --road-class urban_arterial --camera-height 1.55 --vlm-cache data/reviews/survey1 --out outputs/demo</code> · web page: <code>uvicorn cfi_road_auditor.api.app:app --port 8000</code>. Full guide: docs/SETUP.md.</p></div>
<div class="card"><h4>Check it</h4><p class="small"><code>python -m pytest -q tests</code> (41 tests) and <code>python -m cfi_road_auditor.eval.harness --n 60 --known-height</code> before any release; numbers go into docs/EVALUATION.md. The five Gurugram walks with their reviewed checklists are the real-footage regression set.</p></div>
</div>
</section>
<section>
<div class="band" style="padding:4mm 5mm">
<h3>The one sentence to remember</h3>
<p style="margin:1mm 0 0;font-size:9.6pt">Walk the footpath with a camera, and CFI Road Auditor hands you a numbered, photographed, clause-by-clause draft audit that says exactly what is wrong, how serious it is, who must fix it, and what it could not see.</p>
</div>
</section>
{FOOT}</div>''')

doc = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>CFI Road Auditor</title>
<link rel="stylesheet" href="{{ASSETS}}/report.css">
<style>/* tweaks for this report only */</style>
</head>
<body>
''' + "\n".join(P) + "\n</body>\n</html>\n"
open("cfi-road-auditor-overview.html", "w").write(doc)
print("written", len(doc))
