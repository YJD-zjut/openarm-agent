"""Opt-in, retrospective Self/World views of a caller's spatial hypothesis.

No simulator labels, current actuator access, object assignment, grading, implicit
grasp, permission or executable output. Inputs are explicit hypotheses, not truth.
"""
import math
import numpy as np
from agent import spec
from rua_r04.history import frame
from rua_r04b.anchor import tcp
from rua_g2.body import OFFSET
from rua_r05m.guard_feedback import GuardFeedback


def body_samples(sim, reference, start_revision, through_revision):
    """Validate each entry against the saved body and image, count each state once."""
    stream=getattr(sim,"subscriptions",{}).get(reference)
    if (stream is None or type(start_revision) is not int or type(through_revision) is not int
            or not 1<=start_revision<=through_revision<=len(stream.log)):
        raise ValueError("invalid recording interval")
    states=[]
    seen=set()
    for rev in range(start_revision,through_revision+1):
        e,obs=frame(sim,reference,rev)
        b=obs.body
        if (b["body_id"]!="openarm_v1_sim" or b["frame"]!="base" or
                e["contacts"]!=b["finger_contacts"] or e["quat_xyzw"]!=b["quat_xyzw"] or
                e["slides_m"]!=b["finger_slides_m"]):
            raise ValueError("recorded body metadata mismatch")
        sid=b["state_id"]
        if states and states[-1]["body"]["state_id"]==sid:
            if states[-1]["body"]!=b or e["camera"] in states[-1]["cameras"]:
                raise ValueError("conflicting cameras at one state")
            states[-1]["cameras"].append(e["camera"])
            states[-1]["revisions"].append(rev)
            continue
        if sid in seen or (states and b["time_s"]<states[-1]["body"]["time_s"]):
            raise ValueError("recording time or ordering mismatch")
        seen.add(sid)
        T=tcp(obs)
        if not np.isfinite(T).all():
            raise ValueError("invalid body transform")
        states.append(dict(T=T,body=b,cameras=[e["camera"]],revisions=[rev]))
    return states


def hypotheses(states, center_base_m, radius_m):
    """Forward propagation using previous contacts and measured TCP increments.

    A radius relative to a URDF estimate is a caller-controlled proximity model,
    never a physical contact test. Every alternative remains visible.
    """
    if (not isinstance(center_base_m,list) or len(center_base_m)!=3
            or any(type(v) not in (int,float) or not math.isfinite(v) for v in center_base_m)
            or type(radius_m) not in (int,float) or not math.isfinite(radius_m) or radius_m<=0):
        raise ValueError("expected finite center and positive radius")
    p=np.array(center_base_m,dtype=float)
    centers={k:p.copy() for k in ("static","tcp_only","contact_only","contact_and_proximity")}
    rows=[]
    for i,s in enumerate(states):
        b=s["body"]
        T=s["T"]
        flags=b["finger_contacts"]
        if not all(type(flags.get(k)) is bool for k in ("left","right")):
            raise ValueError("missing sampled contact flags")
        if i:
            x=states[i-1]
            delta=T@np.linalg.inv(x["T"])
            for key in ("tcp_only","contact_only","contact_and_proximity"):
                if key!="tcp_only" and not rows[-1]["bilateral"]:
                    continue
                if key=="contact_and_proximity" and rows[-1]["proximity_margin_m"]<0:
                    continue
                centers[key]=delta[:3,:3]@centers[key]+delta[:3,3]
        offset=(T@np.r_[OFFSET,1.])[:3]
        gap=float(np.linalg.norm(centers["contact_and_proximity"]-offset))
        both=flags["left"] and flags["right"]
        rows.append(dict(state_id=b["state_id"],sim_s=b["time_s"],revisions=s["revisions"],
                    cameras=s["cameras"],contacts=dict(flags),bilateral=both,
                    bilateral_transition=None if not i else both!=rows[-1]["bilateral"],
                    hand_reference_base_m=offset.tolist(),proximity_margin_m=radius_m-gap,
                    hypotheses_base_m={key:v.tolist() for key,v in centers.items()}))
    return dict(rows=rows,seed=dict(center_base_m=list(center_base_m),radius_m=radius_m),
                offset_tcp_m=list(OFFSET),offset_source="existing OpenArm URDF-derived estimate, not calibration",
                frame="base",unit="m",physical_identity=None,carrying=None,task_success=None,
                action_snapshot=False,dispatch_authorization=None,new_capture=False,executed=False,
                scope="Retrospective competing positions only. Uses measured TCP increments, previous sampled "
                      "bilateral flags and optional caller-radius proximity to the estimated grip center. "
                      "No feedback between samples; wrong object, slip, release, irregular shapes, missing "
                      "contact, radius and registration error can invalidate every hypothesis. "
                      "No visual re-identification or current pose guarantee.")


def recorded_hypotheses(sim,reference,start_revision,through_revision,center_base_m,radius_m):
    states=body_samples(sim,reference,start_revision,through_revision)
    return dict(hypotheses(states,center_base_m,radius_m),run=sim.run.name,reference=reference,
                source="one recorded subscription, archived body measurements; no new physics")


class MotionEvidence(GuardFeedback):
    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        tools.append(spec("recorded_motion_hypotheses",
            "只读。对已有订阅及自选起点中心假设、半径尺度（Base 米），比较静止、随手、双指接触及接触加邻近的历史运动估计。"
            "可能滑移、误绑、漏采或估错半径。不判持物、身份、任务成败或动作许可。",
            dict(reference=dict(type="string",minLength=1),start_revision=dict(type="integer",minimum=1),
                 through_revision=dict(type="integer",minimum=1),radius_m=dict(type="number",exclusiveMinimum=0.),
                 center_base_m=dict(type="array",items=dict(type="number"),minItems=3,maxItems=3)),
            ["reference","start_revision","through_revision","center_base_m","radius_m"]))
        return cfg,tools,prompt,budget

    def call(self,sim,name,args,ev):
        if name!="recorded_motion_hypotheses":
            return super().call(sim,name,args,ev)
        try:
            return recorded_hypotheses(sim,**args)
        except (KeyError,ValueError,IndexError,TypeError,OSError,np.linalg.LinAlgError) as exc:
            return dict(error=str(exc)[:200],dispatched=False,dispatch_authorization=None)
