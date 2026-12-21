"""3302 only. No task argument, target hint or task predicate."""
import json
import numpy as np
from r01_first_record import RecordedScope

BOTTLES = (19, 21)
SIDE = {14: 0, 15: 0, 16: 1, 17: 1}
PAD = (69, 72)
TOTAL = {"witness": 189, "01": 375, "02": 375}
EXT = 5


def budget(cap, steps, cmd):
    if cap not in TOTAL.values() or steps < 10:
        raise ValueError("invalid A1 capacity")
    if 'watch_pixel' in cmd or 'drive_steps' in cmd or 'stabilize_release' in cmd or 'release_control' in cmd or 'release_continuity' in cmd or 'continuation' in cmd:raise ValueError('fixed profile')
    if steps + reserve(cmd) > cap - (0 if "maintain" in cmd else EXT):
        raise ValueError("insufficient_segment_budget")


def reserve(cmd):
    if 'watch_pixel' in cmd:
        from r04b_watchdog import validate
        if set(cmd)!={'xyz','quat','watch_pixel'}:raise ValueError('watched translation only')
        validate(cmd['watch_pixel'])
        return 54
    if 'continuation' in cmd:
        if cmd['continuation']!='contact_checked' or not {'xyz','quat'}<=set(cmd) or 'until_support' in cmd:
            raise ValueError('unsupported continuation')
        return reserve({k:v for k,v in cmd.items() if k!='continuation'})
    if 'stabilize_release' in cmd:
        if cmd['stabilize_release'] is not True or cmd.get('grip')!=-1:
            raise ValueError('release damping only')
        return reserve({k:v for k,v in cmd.items() if k!='stabilize_release'})
    if 'release_continuity' in cmd:
        if cmd['release_continuity'] not in ('hand_or_table','supported_open') or cmd.get('grip')!=-1:
            raise ValueError('unsupported release continuity')
        if cmd['release_continuity']=='supported_open' and cmd.get('release_control')!='zero_increment':
            raise ValueError('supported open requires zero arm increments')
        return reserve({k:v for k,v in cmd.items() if k!='release_continuity'})
    if 'release_control' in cmd:
        if cmd['release_control']!='zero_increment' or cmd.get('grip')!=-1:
            raise ValueError('unsupported release control')
        return reserve({k:v for k,v in cmd.items() if k!='release_control'})
    if "motion_criteria" in cmd:
        from r02_motion_criteria import criteria
        criteria(cmd["motion_criteria"])
        cmd={k:v for k,v in cmd.items() if k!="motion_criteria"}
    # Landing uses the same optional convergence contract as ordinary movement.
    if set(cmd)=={"xyz","quat","until_support"} and cmd["until_support"] is True:
        return 54
    if set(cmd)=={"xyz","quat","hold_steps"}:
        n=cmd["hold_steps"]
        if type(n) is not int or not 1<=n<=54:raise ValueError("hold_window")
        return n
    if cmd == {"maintain": EXT}:
        return EXT
    if set(cmd)=={"grip","drive_steps"}:
        n=cmd['drive_steps']
        if type(n)!=int or n<=0 or type(cmd['grip'])!=int or cmd['grip'] not in (-1,1):
            raise ValueError("invalid drive")
        return n
    if set(cmd) == {"grip"} and cmd["grip"] in (-1, 1):
        return 12
    if set(cmd) == {"xyz", "quat"}:
        return 54
    raise ValueError("command outside A1")


def precheck(f, cmd):
    if cmd.get("grip") == -1:
        if not f["empty"] and not f["supported"]:
            raise ValueError("release_support_unconfirmed")
    elif not (f["empty"] or f["opposed_recent"]):
        raise ValueError("load_uncertain")
    if "maintain" in cmd and not f["opposed_recent"]:
        raise ValueError("no_hold_evidence")


def inward(m, d, g, side, p, n, dist):
    if g not in (PAD[side], PAD[side] - 1):
        return False
    a, b = d.geom_xpos[[PAD[side], PAD[1 - side]]]
    v = b - a
    box = m.geom_aabb[g]
    local = d.geom_xmat[g].reshape(3, 3).T @ (p - d.geom_xpos[g])
    return bool(
        np.isfinite([*p, *n, dist]).all()
        and 0 < (p - a) @ v < v @ v
        and n @ v > 0
        and np.all(abs(local - box[:3]) <= box[3:] + abs(dist) / 2 + 1e-10)
    )


def scan(m, d, parts):
    fingers = []
    other = []
    pairs = []
    rows = []
    for c in d.contact[: d.ncon]:
        g, h = map(int, c.geom)
        if min(g, h) < 0:
            raise ValueError("unmapped geometry")
        a, b = map(int, m.geom_bodyid[[g, h]])
        n = c.frame[:3]
        pairs.append(
            [g, h, a, b, float(c.dist), c.pos.tolist(), n.tolist(), int(c.efc_address)]
        )
        if not np.isfinite([*c.pos, *n, c.dist]).all():
            raise ValueError("invalid contact")
        if a not in parts and b not in parts:
            other.append((a, b))
            continue
        if a not in parts:
            a, b, g, n = b, a, h, -n
        ok = a in SIDE and b in BOTTLES and inward(m, d, g, SIDE[a], c.pos, n, c.dist)
        rows.append((a, "local" if ok else None))
        fingers.append((a, b, ok))
    site = d.site("gripper0_grip_site")
    objects = {}
    for b in BOTTLES:
        links = [y if x == b else x for x, y in other if b in (x, y)]
        boxes = np.where((m.geom_bodyid == b) & (m.geom_type == 6))[0]
        bottom = min(
            d.geom_xpos[i, 2] - abs(d.geom_xmat[i].reshape(3, 3)[2]) @ m.geom_size[i]
            for i in boxes
        )
        objects[b] = dict(
            clearance=float(bottom - d.geom_xpos[6, 2]),
            links=links,
            xyz=d.xpos[b].tolist(),
            quat=d.xquat[b].tolist(),
            rel=(site.xmat.reshape(3, 3).T @ (d.xpos[b] - site.xpos)).tolist(),
        )
    return rows, dict(
        pairs=pairs,
        fingers=fingers,
        objects=objects,
        tcp=site.xpos.tolist(),
        basis=site.xmat.tolist(),
        pads=d.geom_xpos[list(PAD)].tolist(),
    )


class Track:
    def __init__(self):
        self.body = None
        self.air = False
        self.anchor = None
        self.prev = None
        self.facts = dict(empty=True, supported=False, opposed_recent=False)

    def update(self, x, action, loaded):
        hits = x["fingers"]
        if any(not ok for a, b, ok in hits):
            return "outside contact scope"
        bodies = {b for a, b, ok in hits}
        if len(bodies) > 1:
            return "multiple bodies"
        if bodies:
            b = next(iter(bodies))
            if self.body is None:
                if action != "close":
                    return "unexpected contact"
                self.body = b
            if self.body != b:
                return "changed body"
        if self.body is None:
            return
        o = x["objects"][self.body]
        if set(o["links"]) - {1}:
            return "payload collision"
        support = 1 in o["links"]
        if self.air and support and loaded:
            if not getattr(self,"until_support",False) or action!="carry":
                return "support recontact"
            from r03d_support import tabletop
            if not tabletop(x,self.body):
                return "support geometry unknown"
            self.landed=True
        if getattr(self,"landed",False):
            from r03d_support import tabletop
            if not support or not tabletop(x,self.body):
                return "support lost or changed"
        self.air = not support
        if action == "release" and not support:
            # A declared release starts with confirmed table support. During
            # opening, distinguish table support from still-carried load.
            paired={SIDE[a] for a,b,ok in hits if ok}=={0,1}
            rel_now=np.asarray(o['rel'])
            carried=(paired and self.anchor is not None and np.isfinite(rel_now).all()
                     and np.linalg.norm(rel_now-self.anchor)<=0.008)
            held_transition=getattr(self,'release_continuity',None)=='hand_or_table' and carried
            opening=getattr(self,'release_continuity',None)=='supported_open'
            if opening:
                # Opening may remove both hand contacts before soft table
                # contact resumes. This is not a supported=true observation.
                tcp=np.asarray(x['tcp'])
                if (not hasattr(self,'release_origin') or tcp.shape!=(3,) or not np.isfinite(tcp).all() or
                    np.linalg.norm(tcp-self.release_origin)>self.release_span):
                    return 'release hand motion outside pad scope'
                height=o.get('clearance')
                if not isinstance(height,(int,float,np.floating)) or not np.isfinite(height) or height>self.release_span:
                    return 'release object outside pad-height scope'
            if not (held_transition or opening):
                return "release support lost"

        opposed = {SIDE[a] for a, b, ok in hits} == {0, 1}
        rel = np.array(o["rel"])
        if not np.isfinite(rel).all():
            return "missing relative pose"
        # One pad half-length: conservative scope of this witness, not a drop label.
        if loaded:
            if not opposed or self.anchor is None:
                return "load continuity unknown"
            if np.linalg.norm(rel - self.anchor) > 0.008:
                return "relative motion outside scope"
        recent = (
            opposed
            and self.prev is not None
            and np.linalg.norm(rel - self.prev) <= 0.008
        )
        self.prev = rel if opposed else None
        self.facts = dict(empty=False, supported=support, opposed_recent=bool(recent))
        if action == "release" and not hits:
            self.prev = None


class A1Scope(RecordedScope):
    def __init__(self, env, path):
        super().__init__(env, path)
        self.track = Track()
        self.fixed = None
        self.done = False
        if (
            self.m.nu != 9
            or self.m.opt.timestep != 0.002
            or [self.m.body(i).name for i in (1, 19, 21)]
            != ["floor", "ketchup_1_main", "bbq_sauce_1_main"]
            or [self.m.actuator(i).name for i in (7, 8)]
            != ["gripper0_gripper_finger_joint1", "gripper0_gripper_finger_joint2"]
        ):
            raise RuntimeError("unverified fixture")

    def begin(self, key, action, center, count, cmd=None):
        if center is not None or self.done:
            raise RuntimeError("nonlocal or sealed")
        self.loaded = False
        if cmd is not None:
            if self.fixed is None or not np.array_equal(self.d.ctrl[-2:], self.fixed):
                raise RuntimeError("stale actuator targets")
            precheck(self.track.facts, cmd)
            self.loaded = self.track.facts["opposed_recent"] and action != "release"
            if action == "carry" and self.track.facts["empty"]:
                action = "move"
            if self.loaded and self.track.anchor is None:
                self.track.anchor = self.track.prev.copy()
            if "maintain" in cmd:
                if action != "carry" or self.fixed is None:
                    raise RuntimeError("unconfirmed target")
                self.done = True
        super().begin(key, action, None, count, cmd)

    def sample(self, d, index, terminal=False):
        self.index = index
        self.terminal = terminal
        if (
            not terminal
            and abs(
                self.d.time
                - self.t0
                - ((index[0] - 1) * self.width + index[1] - 1) * self.m.opt.timestep
            )
            > 1e-9
        ):
            self.review.flag(index, "substep_clock")
        return super().sample(d, index, terminal)

    def contacts(self, d, details):
        rows, x = scan(self.m, d, self.parts)
        previous = dict(self.track.facts)
        error = self.track.update(x, self.review.action, self.loaded)
        if getattr(self,'continuous',False):
            if error and not hasattr(self,'first_invalid_contact'):
                self.first_invalid_contact=dict(index=self.index,reason=error,last_valid=previous,operation=self.key)
            if hasattr(self,'first_invalid_contact'):
                x.update(contact_invalid_since=self.first_invalid_contact)
                # Do not roll a stale boundary into the authorization state.
                # Legacy boolean fields now mean "confirmed"; no claim on unknowns.
                self.track.facts=dict(empty=False,supported=False,opposed_recent=False)
        if (self.terminal and self.review.action=='release' and
                getattr(self.track,'release_continuity',None)=='supported_open' and not error):
            from r03d_support import tabletop
            if not tabletop(x,self.track.body):
                error='release boundary table support unconfirmed'
                self.track.facts=dict(empty=False,supported=False,opposed_recent=False)
                if getattr(self,'continuous',False) and not hasattr(self,'first_invalid_contact'):
                    self.first_invalid_contact=dict(index=self.index,reason=error,last_valid=previous,operation=self.key)
        ctrl = self.d.ctrl[-2:].copy()
        if self.done and not np.array_equal(ctrl, self.fixed):
            error = "changed finger target"
        if not np.isfinite(ctrl).all():
            error = "nonfinite target"
        if self.terminal:
            self.fixed = ctrl
            if self.review.action == "release" and not x["fingers"] and not error and not hasattr(self,"first_invalid_contact"):
                self.track = Track()
        x.update(
            key=self.key,
            index=self.index,
            terminal=self.terminal,
            time=float(self.d.time),
            ctrl=ctrl.tolist(),
            action=self.review.action,
            facts=self.track.facts,
            error=error,
        )
        with (self.path.parent / "a11.jsonl").open("a") as stream:
            print(json.dumps(x, allow_nan=False), file=stream)
        details.extend(x["fingers"])
        if error and all(v for _, v in rows):
            # Preserve the actual pairs alongside an explicit coverage fault.
            self.review.flag(self.index, error)
        return rows
