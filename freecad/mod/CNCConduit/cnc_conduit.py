# -*- coding: utf-8 -*-
"""Live conduits for the v14 FreeCAD Assembly (owner 2026-11-30): each moving conduit is a FeaturePython object whose shape is rebuilt
from the current placements of the two assembly parts that hold its ends, so the conduit follows when Y / X / Z are dragged or the
Simulation plays.

The centre-line rules are the same as freecad/v14/22_conduit_v14.py (roll_y / roll / hang); 22 stays the reference and runs the checks.
Points are given in machine coordinates at home; an end's current position is part.Placement * point (the assembly parts sit at the
identity placement at home).

Install (once): link or copy this folder into FreeCAD's user Mod folder (FreeCAD 1.1: %APPDATA%\\FreeCAD\\v1-1\\Mod\\CNCConduit).
Without it the file still opens; the conduits then keep their last shape and do not follow."""
import json, math
import FreeCAD as App, Part
from FreeCAD import Vector as V

_LIVE = set()          # (document name, object name) of every live conduit, for the placement observer


# ---------------- centre lines (same rules as 22_conduit_v14.py)
def roll_y(A, B, g):
    """Y rolling loop: drop from the fixed end A, quarter bend into the lower leg (-y), half-circle bend, upper leg back (+y) to the
    moving end; the bend sits at yb = (yl + ym) / 2 - K (it moves half the table travel)"""
    x, R = g['x'], g['R']; ym = B.y
    yb = (g['yl'] + ym) / 2 - g['K']; zc = g['zl'] + R
    q = [(x, A.y, A.z - (A.z - zc) * k / 8) for k in range(9)]
    q += [(x, g['yl'] + R * math.cos(t), zc - R * math.sin(t)) for t in [math.pi / 2 * k / 10 for k in range(1, 11)]]
    q += [(x, g['yl'] - (g['yl'] - yb) * k / 12, g['zl']) for k in range(1, 13)]
    q += [(x, yb - R * math.sin(t), zc - R * math.cos(t)) for t in [math.pi * k / 20 for k in range(1, 21)]]
    q += [(x, yb + (ym - yb) * k / 10, g['zu']) for k in range(1, 11)]
    return q


def roll(A, B, g):
    """rolling loop in the plane of the legs: fixed leg from A, moving leg from B, both along m*x, half circle at xb = (xf+xa)/2 + c"""
    cc, m = g['c'], g.get('m', 1)
    xf, yF, z = A.x, A.y, A.z
    xa, yM = B.x, B.y
    xf, xa = m * xf, m * xa
    xb = (xf + xa) / 2 + cc; yc = (yF + yM) / 2; r = abs(yF - yM) / 2
    q = [(xf + (xb - xf) * k / 12, yF, z) for k in range(13)]
    sgn = 1 if yF > yc else -1
    for k in range(1, 24):
        t = math.pi * k / 24; q.append((xb + r * math.sin(t), yc + sgn * r * math.cos(t), z))
    q += [(xb - (xb - xa) * k / 12, yM, z) for k in range(13)]
    return [(m * u, y, z_) for u, y, z_ in q]


def hang(A, B, L):
    """hanging U: a vertical leg down from each end joined by a half circle in the vertical plane through both ends; the legs share the
    fixed conduit length L"""
    hx, hy = B.x - A.x, B.y - A.y
    dh = math.hypot(hx, hy); r = dh / 2
    ux, uy = (hx / dh, hy / dh) if dh > 1e-9 else (1.0, 0.0)
    dz = A.z - B.z; a = (L - math.pi * r + dz) / 2; b = (L - math.pi * r - dz) / 2
    a = max(a, dz + 5); b = max(b, 5)
    q = [(A.x, A.y, A.z - a * k / 15) for k in range(16)]
    C = (A.x + ux * r, A.y + uy * r, A.z - a)
    for k in range(1, 30):
        t = math.pi * k / 30
        q.append((C[0] - math.cos(t) * ux * r, C[1] - math.cos(t) * uy * r, C[2] - math.sin(t) * r))
    q += [(B.x, B.y, B.z - b * (15 - k) / 15) for k in range(16)]
    return q


def tube(q, D):
    """display solid: a circle at every centre-line point (normal = local direction), joined by a ruled loft into one closed tube.
    ~0.03 s to build and ~15 000 triangles per run (owner 2026-11-30: dragging lagged with the former cylinders + spheres compound,
    ~500 000 triangles and ~0.6 s of FreeCAD meshing per run). A swept circle (MakePipeShell) and Part.makeTube fail or give a wrong
    shape on these centre lines. Display only: 22_conduit_v14.py builds its own solid for the collision checks."""
    pts = [V(*q[0])]
    for p in q[1:]:
        if (V(*p) - pts[-1]).Length > 0.5: pts.append(V(*p))
    pts = thin(pts)
    try:
        rings = []
        for i, p in enumerate(pts):
            d = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]; d.normalize()
            rings.append(Part.Wire(Part.makeCircle(D / 2, p, d)))
        sh = Part.makeLoft(rings, True, True)
        if sh.isValid(): return sh
    except Exception:
        pass
    return Part.makeCompound([Part.makeCylinder(D / 2, (b - a).Length, a, b - a) for a, b in zip(pts[:-1], pts[1:])])


def _key(A, B):
    return tuple(round(v, 2) for v in (A.x, A.y, A.z, B.x, B.y, B.z))


def thin(pts, ang=4.0):
    """drop centre-line points on straight runs: keep a point only where the direction has turned by more than ang degrees since the
    last kept segment (bends keep their points, a straight leg keeps its two ends); about halves the rings and so the rebuild time"""
    if len(pts) < 3: return pts
    out = [pts[0]]; lim = math.cos(math.radians(ang))
    for i in range(1, len(pts) - 1):
        a = pts[i] - out[-1]; b = pts[i + 1] - pts[i]
        if a.Length < 1e-9 or b.Length < 1e-9: continue
        if a.dot(b) / (a.Length * b.Length) < lim: out.append(pts[i])
    out.append(pts[-1])
    return out


# ---------------- the live object
class Conduit:
    def __init__(self, obj):
        obj.Proxy = self
        self._props(obj)

    def _props(self, obj):
        pl = obj.PropertiesList
        add = lambda t, n, d: n in pl or obj.addProperty(t, n, 'Conduit', d)
        add('App::PropertyString', 'Kind', 'centre-line rule: roll_y / roll / hang (as 22_conduit_v14.py)')
        add('App::PropertyLinkGlobal', 'StartPart', 'assembly part that holds the start (empty = fixed frame)')
        add('App::PropertyVector', 'StartPoint', 'start point, machine coordinates at home')
        add('App::PropertyLinkGlobal', 'EndPart', 'assembly part that holds the end')
        add('App::PropertyVector', 'EndPoint', 'end point, machine coordinates at home')
        add('App::PropertyLength', 'Diameter', 'conduit outer diameter (model)')
        add('App::PropertyLength', 'ConduitLength', 'fixed length (hang only)')
        add('App::PropertyString', 'Params', 'rule parameters as JSON (roll_y / roll)')
        add('App::PropertyString', 'Info', 'description')

    def onDocumentRestored(self, obj):
        self._props(obj)
        _register(obj)

    def ends(self, obj):
        """current end points: part placement * home point (start without a part = fixed)"""
        def end(part, p):
            return part.Placement.multVec(p) if part else V(p)
        return end(obj.StartPart, obj.StartPoint), end(obj.EndPart, obj.EndPoint)

    def execute(self, obj):
        A, B = self.ends(obj)
        g = json.loads(obj.Params or '{}')
        if obj.Kind == 'roll_y': q = roll_y(A, B, g)
        elif obj.Kind == 'roll': q = roll(A, B, g)
        else: q = hang(A, B, obj.ConduitLength.Value)
        obj.Shape = tube(q, obj.Diameter.Value)
        obj.Placement = App.Placement()   # the shape is in machine coordinates
        self._last = _key(A, B)

    def dumps(self): return None
    def loads(self, state): return None
    __getstate__, __setstate__ = dumps, loads


class ViewProviderConduit:
    def __init__(self, vobj): vobj.Proxy = self
    def attach(self, vobj): self.Object = vobj.Object
    def getIcon(self): return ''
    def dumps(self): return None
    def loads(self, state): return None
    __getstate__, __setstate__ = dumps, loads


def make(doc, name, kind, start_part, start_point, end_part, end_point, D, length=0.0, params=None, info='', group=None):
    o = doc.addObject('Part::FeaturePython', name)
    Conduit(o)
    o.Kind, o.StartPart, o.StartPoint, o.EndPart, o.EndPoint = kind, start_part, V(*start_point), end_part, V(*end_point)
    o.Diameter, o.ConduitLength, o.Params, o.Info = D, length, json.dumps(params or {}), info
    if App.GuiUp:
        ViewProviderConduit(o.ViewObject)
        o.ViewObject.ShapeColor = (0.22, 0.24, 0.27)
    if group is not None: group.addObject(o)
    _register(o)
    o.recompute()
    return o


# ---------------- follow the parts: the assembly moves parts by setting their Placement (dragging and the Simulation both); a document
# observer rebuilds every conduit that hangs on a moved part. Rebuilt on the next event-loop turn so the solver finishes first.
def _register(obj):
    _LIVE.add((obj.Document.Name, obj.Name))
    _Observer.install()


class _Observer:
    _inst = None
    _pending = set()

    @classmethod
    def install(cls):
        if cls._inst is None:
            cls._inst = cls(); App.addDocumentObserver(cls._inst)

    def slotChangedObject(self, obj, prop):
        if prop != 'Placement': return
        try: dname = obj.Document.Name
        except Exception: return
        for d, n in list(_LIVE):
            if d != dname: continue
            c = obj.Document.getObject(n)
            if c is None: _LIVE.discard((d, n)); continue
            if obj in (c.StartPart, c.EndPart): self._schedule(d, n)

    def _schedule(self, d, n):
        if (d, n) in self._pending: return
        self._pending.add((d, n))
        if App.GuiUp:
            from PySide import QtCore
            QtCore.QTimer.singleShot(0, lambda: self._run(d, n))
        else:
            self._run(d, n)

    def _run(self, d, n):
        self._pending.discard((d, n))
        try:
            c = App.getDocument(d).getObject(n)
            if c is None: return
            # the solver rewrites every part's Placement on each drag step: rebuild only when this conduit's ends really moved
            if _key(*c.Proxy.ends(c)) == getattr(c.Proxy, '_last', None): return
            c.Proxy.execute(c); c.purgeTouched()
        except Exception as e:
            App.Console.PrintWarning('CNCConduit: %s not rebuilt: %s\n' % (n, e))
