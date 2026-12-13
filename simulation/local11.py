"""OpenArm local pinch adapter. Wrist confirmation still uses the full envelope."""
from volume10 import VolumeBody, Task
from unified10 import np, axes, half, table, put
from skills11 import sections


class LocalBody(VolumeBody):
    def locate(self, snapshot_id, camera, query, box):
        r = super().locate(snapshot_id, camera, query, box)
        v = self.view(camera)
        _, mask = self.scene.measure(v, query, box, self.run)
        p = (v.xyz[mask & v.valid] - table) @ axes
        _, _, opts = sections(p[p[:, 2] > half[2] + 0.008], 0.088)
        item = r["estimate"]
        # Keep global identity for wrist matching. Reject off-centre and narrow grasps.
        mid = ((np.array(item["top"]) - table) @ axes)[:2]
        usable = [
            o
            for o in opts
            if o["kind"] == "section"
            and 0.036 <= o["width"] <= 0.078
            and np.linalg.norm(o["xy"] - mid) < 0.007
        ]
        self.memo[r["id"]] = (snapshot_id, dict(item, local=usable))
        r["central_widths_m"] = [o["width"] for o in usable]
        return r

    def orientations(self, item):
        h = item["height"]
        self.insertion = min(0.010, h - 0.036)
        self.grasp_height = h + 0.010 - self.insertion
        if item["edge"] or self.insertion < 0.003 or h > 0.13:
            raise ValueError("unconfirmed_clearance_or_visibility")
        if (
            0.046 <= h <= 0.075
            and min(item["span"]) >= 0.036
            and abs(np.diff(item["span"])[0]) < 0.005
        ):
            return super().orientations(item)
        angles = []
        for o in item["local"]:
            a = o["axis"]
            yaw = float(np.rad2deg(np.arctan2(-a[0], a[1]) - item["yaw"]) % 180)
            if not any(abs(x - yaw) < 4 for x in angles):
                angles.extend([yaw, yaw - 180])
        if not angles:
            raise ValueError("no_central_section_36_to_78_mm")
        return angles


class LocalTask(Task):
    sim_class = LocalBody

    def setup(self):
        cfg, api, text, budget = super().setup()
        cfg["hybrid11"] = True
        return cfg, api, text, budget
