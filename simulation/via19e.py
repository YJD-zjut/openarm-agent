"""Add one optional high transit only in an isolated Panda development copy."""
from pathlib import Path
assert Path.cwd().parent.name=='v19e'
p=Path('bridge11.py')
s=p.read_text()
def edit(a,b):
    global s
    assert s.count(a)==1
    s=s.replace(a,b)
edit('    def preview(self, object_id):','''    def transit(self, end):
        start = self.data["eef"]
        if np.linalg.norm(end-start) <= .5:
            return []
        mid = (start+end)/2
        mid[2] = max(start[2], end[2])
        return [mid]

    def preview(self, object_id):''')
edit('[x + [0, 0, 0.085], x],','self.transit(x + [0,0,.085]) + [x + [0, 0, 0.085], x],')
edit('        self.grip(-1)\n        self.go(x + up, q)\n        self.go(x, q)', '''        self.grip(-1)
        points = self.transit(x+up)
        preflight(self.data["eef"],points+[x+up,x,x+up],float(self.data["base_z"]),float(self.data["surface"]))
        for point in points:
            self.go(point,q)
        self.go(x + up, q)
        self.go(x, q)''')
p.write_text(s)
