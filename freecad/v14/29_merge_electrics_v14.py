# -*- coding: utf-8 -*-
"""v14: merge the electrical session's enclosures (column_box/column_box.step, base_cabinet/base_cabinet.step; machine
coordinates) into a copy of the machine model so the electrics can be viewed in FreeCAD together with the machine.
Reads  output/v14/CNC_v14_base.FCStd (machine, unchanged), writes output/v14/CNC_v14_electrics.FCStd.
The electrical session's reference copies of machine parts (same label as a machine part) are left out; everything else goes
into the groups Electrics_column_box / Electrics_base_cabinet.
Run:  CNC_ROOT=$PWD freecadcmd freecad/v14/29_merge_electrics_v14.py       (Windows: set CNC_ROOT first)
Note: *.FCStd is git-ignored except the three v14 models, so the merged file stays local (regenerate any time)."""
import os
import FreeCAD as App, Import

ROOT = os.environ.get('CNC_ROOT') or r'D:\Claude\CNC DESIGN'
SRC = os.path.join(ROOT, 'output', 'v14', 'CNC_v14_base.FCStd')
DST = os.path.join(ROOT, 'output', 'v14', 'CNC_v14_electrics.FCStd')
LOG = os.path.join(ROOT, 'output', 'v14', 'logs', 'v14_merge_electrics.txt')
STEPS = [('column_box', 'Electrics_column_box'), ('base_cabinet', 'Electrics_base_cabinet')]

doc = App.openDocument(SRC)
machine = {o.Label for o in doc.Objects}
out = ['merge electrics into ' + os.path.basename(SRC)]
for d, gname in STEPS:
    path = os.path.join(ROOT, d, d + '.step')
    if not os.path.exists(path):
        out.append('%s: STEP missing (%s), skipped' % (d, path)); continue
    tmp = App.newDocument('tmp_' + d); Import.insert(path, tmp.Name)
    grp = doc.addObject('App::DocumentObjectGroup', gname); grp.Label = gname
    n = skipped = 0
    for o in tmp.Objects:
        if o.TypeId != 'Part::Feature' or o.Shape.isNull() or not o.Shape.Solids: continue
        if o.Label in machine:          # reference copy of a machine part: already in the model
            skipped += 1; continue
        f = doc.addObject('Part::Feature', d + '_' + o.Name); f.Label = o.Label; f.Shape = o.Shape.copy()
        grp.addObject(f); n += 1
    App.closeDocument(tmp.Name)
    out.append('%s: %d solids added to %s, %d reference copies of machine parts skipped' % (d, n, gname, skipped))
doc.recompute()
doc.saveAs(DST)
out.append('saved ' + DST)
os.makedirs(os.path.dirname(LOG), exist_ok=True)
open(LOG, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
print('\n'.join(out))
