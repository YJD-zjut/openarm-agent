import json
import numpy as np


def labels(m):
    names = ["time"]
    for v in (False,True):
        for j in range(m.njnt):
            name = m.joint(j).name or m.body(m.jnt_bodyid[j]).name or str(j)
            group = "robot" if name.startswith(("robot","gripper")) else "scene"
            t = int(m.jnt_type[j])
            axes = []
            if t in (0,2):
                axes += [("linear_velocity_m_s" if v else "position_m", "xyz" if t==0 else "s")]
            if t != 2:
                axes += [("angular_velocity_rad_s" if v else ("quat" if t<2 else "angle_rad"),
                          ("xyz" if v else "wxyz") if t<2 else "s")]
            for kind, dims in axes:
                names.extend(f"{group}/{kind}/{name}/{x}" for x in dims)
    return names


def sample(sim, state, ref, i, success):
    m, d = sim.model._model, sim.data._data
    assert len(state)==1+m.nq+m.nv and np.array_equal(state,np.r_[d.time,d.qpos,d.qvel])
    contacts = sorted({tuple(m.body(m.geom_bodyid[g]).name for g in c.geom) for c in d.contact})
    return dict(step=i+1, contacts=contacts, success=bool(success), command=ref["u"],
                state=state.tolist(), delta=(state-ref["state"]).tolist())


def save(out, m, rows):
    names = labels(m)
    err = np.abs([r["delta"] for r in rows])
    assert err.shape==(len(rows),len(names))
    groups = {}
    for j,name in enumerate(names):
        key = "/".join(name.split("/")[:2])
        k = int(err[:,j].argmax())
        if key not in groups or err[k,j]>groups[key]["peak"]:
            groups[key] = dict(peak=float(err[k,j]),component=name,step=k+1)
    with (out/"states.jsonl").open("w") as f:
        for row,x in zip(rows,err):
            j=int(x.argmax())
            print(json.dumps(dict(row,peak=float(x[j]),component=names[j])),file=f)
    report = dict(first_over=next((i+1 for i,x in enumerate(err) if x.max()>1e-6),None),
                  groups=groups, names=names)
    (out/"trace.json").write_text(json.dumps(report,indent=2))
    print(report["first_over"],groups,flush=True)
