"""v14 fastener audit (owner 2026-11-29, before the machine body goes out for quotes): every hole has its screw / pin, every screw / pin
sits in holes and clamps at least two parts, no fastener runs into solid material. CNC body only (CNC_v14.FCStd, not the coolant base).
Run: CNC_ROOT=$PWD /opt/freecad/bin/freecadcmd freecad/v14/28_fastener_audit_v14.py   Out: output/v14/logs/v14_fastener_audit.txt
Method
- holes: cylindrical faces r <= 13 of every non-fastener part whose axis lies outside the material (concave), grouped by axis; a group
  whose faces cover >= 340 deg at some radius is a hole (fillets and partial grooves drop out)
- a hole is OCCUPIED when a thin probe along its axis (r 0.4 x the smallest radius, full hole length) meets a fastener or another part
- fasteners: label matches bolt / screw / pin / dowel / nut / washer / stud (ball nuts etc. excluded); for each: volume inside any part's
  material (> 1 mm3 = missing or too small hole), parts it touches (< 1 mm: heads sit 0.25..0.5 off their seat in the model), and a
  fastener touching fewer than two parts is listed (the other part may be outside this model: column box, T-nut, split clamp)
"""
import os, re, math, collections
import FreeCAD as App, Part
ROOT = os.environ.get('CNC_ROOT', os.getcwd())
V = App.Vector
doc = App.openDocument(os.path.join(ROOT, 'output', 'v14', 'CNC_v14.FCStd'))
objs = [o for o in doc.Objects if o.TypeId == 'Part::Feature' and not o.Shape.isNull() and o.Shape.Solids]
FAST = re.compile(r'(bolt|screw|_pin|pin_|dowel|_nut$|_nut_\d|washer|stud|rivet|grub)', re.I)
NOTF = re.compile(r'(ballscrew|ball_nut|nut_bracket|nut_housing|nut_seat|Spindle_plug|pinion|ER11_nut)', re.I)
FA = {o.Label: o.Shape for o in objs if FAST.search(o.Label) and not NOTF.search(o.Label)}
BO = {o.Label: o for o in objs if o.Label not in FA}
def spec(o): return getattr(o, 'Spec', '') if 'Spec' in o.PropertiesList else ''
VENDOR = re.compile(r'(vendor|HIWIN|STEP\b|SMC |Basler|HG-KR|catalog)', re.I)
def is_vendor(o): return bool(VENDOR.search(spec(o))) or o.Label.startswith(('X_rail', 'Y_rail', 'Z_rail', 'X_block', 'Y_block', 'Z_block',
    'X_motor', 'Y_motor', 'Z_motor', 'Camera_body', 'Camera_lens', 'Camera_CS', 'Spindle_body', 'Probe_slide', 'Mirror_cover_actuator',
    'X_ballscrew', 'Y_ballscrew', 'Z_ballscrew', 'X_support', 'Y_support', 'Z_support', 'X_coupling', 'Y_coupling', 'Z_coupling'))
def holes(sh):
    grp = collections.defaultdict(list)
    for f in sh.Faces:
        s = f.Surface
        if not isinstance(s, Part.Cylinder) or s.Radius > 13.0: continue
        a = V(s.Axis); a.normalize()
        if a.x < -1e-6 or (abs(a.x) < 1e-6 and (a.y < -1e-6 or (abs(a.y) < 1e-6 and a.z < 0))): a = -a
        c = V(s.Center); c0 = c - a * c.dot(a)                     # axis point closest to the origin
        u0, u1, v0, v1 = f.ParameterRange
        pts = [p.Point.dot(a) for p in f.Vertexes] or [c.dot(a)]
        t0, t1 = min(pts), max(pts)
        if t1 - t0 < 0.3: continue
        mid = c0 + a * ((t0 + t1) / 2)
        try:
            if sh.isInside(mid, 0.01, False): continue           # axis inside material: a boss or a pin, not a hole
        except Exception:
            continue
        key = (round(a.x, 3), round(a.y, 3), round(a.z, 3), round(c0.x, 1), round(c0.y, 1), round(c0.z, 1))
        grp[key].append((round(s.Radius, 2), math.degrees(abs(u1 - u0)), t0, t1, a, c0))
    out = []
    for k, L in grp.items():                                     # split each axis into contiguous segments (a tap at each end = 2 holes)
        L.sort(key=lambda x: x[2]); segs = [[L[0]]]
        for x in L[1:]:
            if x[2] <= max(y[3] for y in segs[-1]) + 0.5: segs[-1].append(x)
            else: segs.append([x])
        for S in segs:
            span = collections.defaultdict(float)
            for r, ang, *_ in S: span[r] += ang
            if max(span.values()) < 340: continue
            a, c0 = S[0][4], S[0][5]
            out.append({'radii': sorted(span), 'a': a, 'c0': c0, 't0': min(x[2] for x in S), 't1': max(x[3] for x in S)})
    return out
ALL = dict(FA); ALL.update({n: o.Shape for n, o in BO.items()})
def occupant(h, owner):
    r = 0.4 * h['radii'][0]; L = h['t1'] - h['t0'] + 4.0          # 2 mm past both ends: catches pads / plugs at the hole mouth
    probe = Part.makeCylinder(r, L, h['c0'] + h['a'] * (h['t0'] - 2.0), h['a']); pb = probe.BoundBox
    hit = []
    for n, s in ALL.items():
        if n == owner or not pb.intersect(s.BoundBox): continue
        try: v = probe.common(s).Volume
        except Exception: v = 0
        if v > 0.02 * probe.Volume: hit.append(n)
    return hit
report = ['v14 fastener audit (CNC body): parts %d, fasteners %d, other parts %d' % (len(objs), len(FA), len(BO)), '']
empty_own, empty_vendor, n_holes = [], [], 0
occ_by_part = []
for n, o in sorted(BO.items()):
    for h in holes(o.Shape):
        n_holes += 1
        occ = occupant(h, n)
        c = h['c0'] + h['a'] * ((h['t0'] + h['t1']) / 2)
        desc = '%-26s D%-14s axis %-18s at (%.1f, %.1f, %.1f) length %.1f' % (n, '/'.join('%g' % (2 * r) for r in h['radii']),
                '(%g,%g,%g)' % (round(h['a'].x, 2), round(h['a'].y, 2), round(h['a'].z, 2)), c.x, c.y, c.z, h['t1'] - h['t0'])
        if not occ: (empty_vendor if is_vendor(o) else empty_own).append(desc)
        elif not any(m in FA for m in occ): occ_by_part.append(desc + '  <- ' + ', '.join(occ))
report += ['HOLES found: %d' % n_holes, '',
           'EMPTY HOLES IN OWN-MADE PARTS (each needs a reason: clearance for a part elsewhere, cable / air / adjust / tool access, or a missing fastener): %d' % len(empty_own)]
report += ['  ' + d for d in empty_own]
report += ['', 'HOLES FILLED BY A PART, NOT A FASTENER (shafts, spigots, pins of bought parts): %d' % len(occ_by_part)] + ['  ' + d for d in occ_by_part]
report += ['', 'EMPTY HOLES IN BOUGHT PARTS (vendor features, usually unused mounting holes; listed for completeness): %d' % len(empty_vendor)]
report += ['  ' + d for d in empty_vendor]
into, lone, joins = [], [], {}
for n, s in sorted(FA.items()):
    bb = s.BoundBox; bb.enlarge(0.1)
    touch = []
    for m, t in ALL.items():
        if m == n or not bb.intersect(t.BoundBox): continue
        try:
            v = s.common(t).Volume if m in BO else 0.0
        except Exception:
            v = 0.0
        if v > 1.0: into.append('%-30s in %-26s %.1f mm3' % (n, m, v))
        try:
            d = s.distToShape(t)[0]
        except Exception:
            d = 9
        if d < 1.0: touch.append(m)                               # heads are modelled 0.25..0.5 off their seat
    joins[n] = touch
    if len([m for m in touch if m in BO]) < 2: lone.append('%-30s touches %s' % (n, ', '.join(touch) or 'nothing'))
report += ['', 'FASTENERS RUNNING INTO SOLID MATERIAL (missing / undersized hole): %d' % len(into)] + ['  ' + x for x in into]
report += ['', 'FASTENERS CLAMPING FEWER THAN TWO PARTS (floating, or the mating hole / part missing): %d' % len(lone)] + ['  ' + x for x in lone]
pins = {n: j for n, j in joins.items() if re.search(r'(_pin(_|$)|dowel|_stud)', n, re.I)}
report += ['', 'LOCATING PINS AND WHAT THEY LOCATE: %d' % len(pins)] + ['  %-24s %s' % (n, ' / '.join(m for m in j if m in BO)) for n, j in sorted(pins.items())]
pairs = collections.Counter()
for n, j in joins.items():
    b_ = sorted(m for m in j if m in BO)
    for i in range(len(b_)):
        for k in range(i + 1, len(b_)): pairs[(b_[i], b_[k])] += 1
report += ['', 'JOINTS (part pairs held by fasteners: count):'] + ['  %-26s + %-26s %d' % (a, b, c) for (a, b), c in sorted(pairs.items())]
open(os.path.join(ROOT, 'output', 'v14', 'logs', 'v14_fastener_audit.txt'), 'w', encoding='utf-8').write('\n'.join(report) + '\n')
