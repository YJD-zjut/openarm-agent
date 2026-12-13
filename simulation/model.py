"""V1 source MJCF plus production link conventions, no ROS imports."""
import os, json
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
import mujoco as mj

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WS = Path(os.getenv("OPENARM_SIM_ROOT", HERE / ".external")).resolve()
ASSETS = WS / "assets/v1"
URDF = WS / "stock.urdf"


def read(p):
    return json.loads(Path(p).read_text())


def fmt(a):
    return " ".join(str(float(v)) for v in a)


def vec(s):
    return np.fromstring(s, sep=" ")


def quat(R):
    return fmt(np.roll(Rotation.from_matrix(R).as_quat(), 1))


def pose(p, R):
    T = np.eye(4)
    T[:3, 3] = p
    T[:3, :3] = R
    return T


def inline(path):
    root = ET.parse(path).getroot()
    for el in list(root.iter()):
        for idx, x in reversed(list(enumerate(list(el)))):
            if x.tag == "include":
                el.remove(x)
                for node in reversed(list(inline(path.parent / x.get("file")))):
                    el.insert(idx, node)
    return root


cal = read(ROOT / "docs/v25_calibration/TRANSFORMS.json")
scene = read(ROOT / "config/scene/measured_20261130.json")["protected"]
K = (
    read(HERE / "intrinsics.json")
    if (HERE / "intrinsics.json").exists()
    else {
        n: dict(width=640, height=480, fx=610, fy=610, ppx=320, ppy=240)
        for n in ("d415", "d435")
    }
)


def box(o):
    p = o["pose"]
    return (
        np.array(list(p["position"].values())),
        Rotation.from_quat(list(p["orientation"].values())).as_matrix(),
        np.array(o["primitives"][0]["dimensions"]) / 2,
    )


table, axes, half = box(scene["front_table"]["value"])


def make(cfg, *, backdrop=False):
    x = inline(ASSETS / "pedestal/bimanual.xml")
    x.find("compiler").set("meshdir", str(ASSETS / "meshes"))
    x.remove(x.find("keyframe"))
    if backdrop:
        # Viewer-only assets. Keep the ground out of contact detection.
        asset = ET.SubElement(x, "asset")
        ET.SubElement(
            asset, "texture", type="skybox",
            builtin="gradient", rgb1=".24 .34 .46", rgb2=".78 .83 .86",
            width="512", height="3072",
        )
        ET.SubElement(
            asset, "texture", name="tiles", type="2d", builtin="checker",
            rgb1=".26 .32 .40", rgb2=".40 .47 .55", width="512", height="512",
        )
        ET.SubElement(
            asset, "material", name="floor", texture="tiles", texuniform="true",
            emission=".67", texrepeat="2.5 2.5", specular="0", reflectance="0",
        )
    world = x.find("worldbody")
    if backdrop:
        ET.SubElement(
            world, "geom", name="display_floor", type="plane", size="0 0 .1",
            pos="0 0 -.0001", material="floor", contype="0", conaffinity="0",
        )
    ET.SubElement(world, "light", pos="0 0 1.7", dir=".2 0 -1", diffuse=".6 .6 .6")
    # Legacy URDF places 2,4,6 link origins along the revolute axis.
    joints = {j.find("child").get("link"): j for j in ET.parse(URDF).findall("joint")}
    for body in world.iter("body"):
        name = body.get("name")
        if name not in joints:
            continue
        j = joints[name]
        o = j.find("origin")
        off = vec(o.get("xyz"))
        body.set("pos", fmt(off))
        body.set(
            "quat", quat(Rotation.from_euler("xyz", vec(o.get("rpy"))).as_matrix())
        )
        if name.endswith(("link2", "link4", "link6")):
            shift = off.copy()
            shift[2] = 0
            assert (
                np.linalg.norm(np.cross(shift, vec(j.find("axis").get("xyz")))) < 1e-9
            )
            for node in list(body):
                if node.tag in ("geom", "inertial", "site"):
                    node.set("pos", fmt(vec(node.get("pos", "0 0 0")) - shift))
        if body.find("joint") is not None:
            a = body.find("joint")
            assert a.get("name") == j.get("name")
            a.set("axis", j.find("axis").get("xyz"))
            if j.get("type") == "revolute":
                l = j.find("limit")
                a.set("range", l.get("lower") + " " + l.get("upper"))
        if body.find("inertial") is not None:
            body.set("gravcomp", str(cfg.get("gravcomp", 1)))

    def link(n):
        return world.find(".//body[@name='openarm_right_" + n + "']")

    ET.SubElement(
        world,
        "geom",
        name="front_table",
        type="box",
        size=fmt(half),
        pos=fmt(table),
        quat=quat(axes),
        rgba=".65 .61 .52 1",
    )
    if "barrier11" in cfg:
        u, v, a, b, height = cfg["barrier11"]
        ET.SubElement(world, "geom", name="barrier", type="box",
                      size=fmt([a,b,height/2]), quat=quat(axes),
                      pos=fmt(table+axes@[u,v,half[2]+height/2]), rgba=".4 .4 .4 1")
    p, R, h = box(scene["right_d435_bracket_envelope"]["value"]["object"])
    ET.SubElement(
        link("hand"),
        "geom",
        name="bracket",
        type="box",
        size=fmt(h),
        pos=fmt(p),
        quat=quat(R),
        rgba=".15 .15 .16 1",
    )
    for name, parent, key in [
        ("d415", world, "T_base_d415"),
        ("d435", link("hand_tcp"), "T_tcp_d435"),
    ]:
        T = np.array(cal[key])
        k = K[name]
        ET.SubElement(
            parent,
            "camera",
            name=name,
            pos=fmt(T[:3, 3]),
            quat=quat(T[:3, :3] @ np.diag([1, -1, -1])),
            sensorsize="6.4 4.8",
            resolution="640 480",
            focalpixel=fmt([k["fx"], k["fy"]]),
            principalpixel=fmt([320 - k["ppx"], 240 - k["ppy"]]),
        )
        if name == "d435":
            ET.SubElement(
                parent,
                "geom",
                name="d435_case",
                type="box",
                pos=fmt(T[:3, 3] - T[:3, 2] * 0.014),
                quat=quat(T[:3, :3]),
                size=".045 .012 .012",
                rgba=".13 .14 .15 1",
            )
    for i, (u, v, yaw, color) in enumerate(cfg.get("objects", [[0, -0.12, 0, "red"]])):
        shape, dims = cfg["shapes09"][i] if "shapes09" in cfg else ("box",[.05]*3)
        size = np.asarray(dims) / 2
        if shape not in ("box","cylinder","fruit","arc","flask") or len(size)!=(2 if shape=="cylinder" else 3) or not np.all(size>0):
            raise ValueError("invalid full dimensions")
        r = axes @ Rotation.from_euler("z", yaw).as_matrix()
        b = ET.SubElement(
            world,
            "body",
            name=f"object{i}",
            pos=fmt(table + axes @ [u, v, half[2] + size[-1] + .0005]),
            quat=quat(r),
        )
        ET.SubElement(b, "freejoint")
        if shape in ("fruit","arc","flask"):
            from assets10 import add
            add(b,shape,size,{"yellow":"1 .77 .03 1","red":".89 .045 .025 1","blue":".03 .18 .84 1","orange":"1 .35 .01 1"}[color],i,cfg.get("mass",.055))
            continue
        ET.SubElement(
            b,
            "geom",
            name=f"block{i}",
            type=shape,
            size=fmt(size),
            mass=str(cfg.get("mass", 0.055)),
            friction="1 .005 .0001",
            rgba={"green": ".03 .72 .12 1", "yellow": ".9 .7 .04 1", "red": ".85 .04 .03 1", "blue": ".04 .1 .8 1", "grey": ".5 .5 .5 1"}[
                color
            ],
        )
    m = mj.MjModel.from_xml_string(ET.tostring(x, encoding="unicode"))
    m.vis.map.znear = 0.004
    if backdrop:
        m.vis.rgba.haze[:] = [.53, .61, .69, 1]
        m.vis.rgba.fog[:] = m.vis.rgba.haze
        m.vis.map.fogstart, m.vis.map.fogend = 1.8, 8
    if "pad_mu" in cfg:
        for side in ["left", "right"]:
            m.geom("openarm_right_" + side + "_finger_collision").friction[0] = cfg[
                "pad_mu"
            ]
    for i in range(m.nu):
        if "finger" in m.actuator(i).name:
            continue
        kp = m.actuator_gainprm[i, 0] * cfg.get("gain", 3)
        m.actuator_gainprm[i, 0] = kp
        m.actuator_biasprm[i, 1:3] = [
            -kp,
            -cfg.get("velocity_gain", 4) * abs(m.actuator_biasprm[i, 2]),
        ]
        m.actuator_forcerange[i] *= cfg.get("torque_scale", 1.0)
    m.dof_damping[:18] *= cfg.get("damping", 1)
    m.dof_frictionloss[:18] *= cfg.get("friction", 1)
    for i in range(1, m.nbody):
        if m.body(i).name.startswith("openarm_"):
            m.body_mass[i] *= cfg.get("mass_scale", 1.0)
            m.body_inertia[i] *= cfg.get("mass_scale", 1.0)
    mj.mj_setConst(m, mj.MjData(m))
    return m
