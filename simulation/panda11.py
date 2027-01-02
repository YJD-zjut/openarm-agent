"""LIBERO simulation process. Only RGB-D, calibration and proprioception exit via wire."""
import json, sys
from limits13 import check, support
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation as R
from r02_motion_criteria import criteria, reached


def worker(out, states, index, isolated=False, first=False,a11=None,d46=False,load_audit=False,loaded_clock=False,damped_hold=False,continuous=False,cue=None,sensor=False,directed=False,signal=None,joint_diagnostic=False,ora_level=False,ora_hold=False,ora_descent=False,full_lower=False,ora_ramp=False):
    from libero.libero import get_libero_path
    from libero.libero.envs import OffScreenRenderEnv
    from robosuite.utils import camera_utils as cu

    task = next(
        (Path(get_libero_path("bddl_files")) / "libero_spatial").glob(
            "*from_table_center*"
        )
    )
    if Path(states).parent.name == "v12":
        from suite12 import TASKS

        task = Path(get_libero_path("bddl_files")) / (
            TASKS[Path(states).stem] + ".bddl"
        )
    fixture = Path(states).parent.parent.name == "cross14"
    if fixture:
        task = Path(states).with_name("task.bddl")
        assert index == 0
    boxes=None
    if first:
        cfg0=json.loads((out/"config.json").read_text())
        if 'r03e_boxes' in cfg0:
            import r03e_boxes
            boxes=r03e_boxes.verify(cfg0,states,index,d46,a11)
        import r01_first_record
        r01_first_record.bind(out,boxes)
    if continuous:
        from r03re_window import bind
        if not isolated or not first:raise ValueError('isolated only')
        bind(cfg0,boxes,first,fixture,index,d46,a11,load_audit,loaded_clock,damped_hold)
    if ora_ramp and not (full_lower and boxes=='R08Z'):
        raise ValueError('isolated jaw comparison only')
    if full_lower:
        if not (ora_level and ora_hold and not ora_descent):
            raise ValueError('isolated full-matrix descent only')
        from rua_r08f import osc_mode
    if ora_descent and not (ora_level and ora_hold):
        raise ValueError('isolated descent comparison only')
    if ora_level or ora_hold:
        if not (continuous and directed and d46 and boxes in ('R08Y','R08Z') and signal=='steady'
                and load_audit and not joint_diagnostic and sensor):
            raise ValueError('isolated level transfer required')
        from rua_r08f.ora_transit import applies,Transfer,jaw_hold
    if joint_diagnostic:
        if not (continuous and directed and d46 and boxes==joint_diagnostic and signal=='steady' and load_audit):
            raise ValueError('mismatched isolated joint diagnostic')
        from rua_r08f.tracking import prepare as prepare_comparison
    env = OffScreenRenderEnv(
        bddl_file_name=str(task),
        camera_heights=384,
        camera_widths=384,
        camera_depths=True,
        **({"ignore_done": True} if continuous else {}),
    )
    from servo13 import Servo

    servo = Servo(json.loads((out / "config.json").read_text()))
    clock = None
    if d46 and (out / "config.json").exists():
        mode = json.loads((out / "config.json").read_text()).get("r02_clock")
        if mode is not None:
            from r02_clock import Clock
            clock = Clock(out,mode)
    if directed:
        if not (isolated and continuous and sensor and servo.mode=='old' and not servo.model.size):
            raise ValueError('isolated baseline translation required')
        from rua_r05.direction import directed_translation
    if sensor:
        if not continuous or loaded_clock or clock is not None:
            raise ValueError('isolated sensor profile')
        from rua_r05.clock import SensorClock
        if signal is not None:
            from rua_r06.signal import SignalClock
            if not directed or boxes not in ('R05W','R07W','R08X','R08Y','R08Z'):raise ValueError('signal fixture binding')
            clock=SignalClock(out,signal)
            clock.compress_packets=full_lower
        else:
            clock=SensorClock(out)
    if loaded_clock:
        if not (d46 and boxes=='E02' and a11==375 and clock is None):
            raise ValueError('isolated clock binding')
        from r02_clock import Clock
        if cue is not None:
            from r04_clock import CueClock
            clock=CueClock(out,cue)
        else:clock=Clock(out,'D2',capture_step=75)
    priv = out / "evaluation"
    priv.mkdir()
    if damped_hold and not (d46 and boxes in ('E02','E05') and a11==375):
        raise ValueError('isolated hold binding')
    loads=None
    if load_audit and not (d46 and boxes in ('E02','E05','R04A','R04B','R04C','R04D','R04E','R04F','R04G','R05W','R07W','R08X','R08Y','R08Z') and a11==375):
        raise ValueError('isolated boxes required')
    count = 0
    try:
        if load_audit:
            from r03re_window import receipt as profile_receipt
            (out/'re_window.json').write_text(json.dumps(dict(profile_receipt(env,continuous),**({'clock_step':75} if loaded_clock else {}),**({'sensor_period_steps':5} if sensor else {}),**({'signal':signal} if signal else {}),**({'directed_empty':True} if directed else {}),**({'ora_level':True} if ora_level else {}),**({'ora_hold':True} if ora_hold else {}),**({'ora_descent':True} if ora_descent else {}),**({'full_lower':True,'packets':'deflate'} if full_lower else {}),**({'ora_ramp':True} if ora_ramp else {}))))
        env.seed(101)
        env.reset()
        initial=np.load(states,allow_pickle=False)[index]
        if boxes:
            r03e_boxes.check(env.sim.model._model)
            initial=r03e_boxes.initial(boxes,initial)
        obs = env.set_init_state(initial)

        if fixture:
            cam = json.loads(Path(states).with_name("cameras.json").read_text())["far"]
            idx = env.sim.model.camera_name2id("agentview")
            env.sim.model.cam_pos[idx] = cam["pos"]
            env.sim.model.cam_quat[idx] = cam["quat"]
            env.sim.model.cam_fovy[idx] = cam["fovy"]
            env.sim.forward()
        base = float(env.robots[0].base_pos[2])
        surface = None

        def state():
            return dict(
                eef=obs["robot0_eef_pos"],
                quat=obs["robot0_eef_quat"],
                jaw=obs["robot0_gripper_qpos"],
                time=float(env.sim.data.time),
            )

        support_mode=False
        paced=False
        open_anchor=False
        jaw_anchor=False
        scope=None
        if isolated:
            from r01_scope import Scope, REV
            if a11:
                from r01_a11_guard import A1Scope as Scope, budget, EXT
                if d46:
                    from r01_d046 import Window as Scope
                if first and fixture and Path(states).parent.name in ('5100','5101'):
                    from r03d_layout import verify
                    verify(states,json.loads((out/'config.json').read_text()),index,d46,a11)
                elif first and fixture and Path(states).parent.name=='3502':
                    from r02_family import verify
                    verify(states,json.loads((out/'config.json').read_text()),index,d46,a11)
                elif not first or not fixture or Path(states).parent.name not in ('3302','4102') or a11 not in ((172,375) if d46 else (189,375)):
                    raise ValueError('A1 scope')
            scope=Scope(env,priv/'boundary.jsonl')
            if d46:
                scope.attach(env,servo,a11)
                scope.continuous=continuous
                scope.measured=state
                scope.g=-1.
                cfg=json.loads((out/"config.json").read_text())
                if boxes:cfg.pop('r03e_boxes')
                if 'r03d_support' in cfg:
                    from r03d_support import validate_config
                    validate_config(cfg)
                    support_mode=True
                    paced=cfg['r03d_support']=='table_paced'
                    open_anchor=paced or cfg['r03d_support']=='table_anchor'
                    cfg={k:v for k,v in cfg.items() if k!='r03d_support'}
                if 'r03d_close' in cfg:
                    from r03d_anchor import enabled
                    jaw_anchor=enabled(cfg,first,fixture,a11,index)
                if "r02_motion_criteria" in cfg:
                    scope.base_motion_criteria=criteria(cfg["r02_motion_criteria"])
            if load_audit:
                from r03f_reaction import attach
                loads=attach(env,scope,priv/'loads.jsonl.gz')
            scope.begin(('init',REV),'reset',None,0)

        jaw_drive=None
        if ora_ramp:
            from rua_r08f.panda_ramp import JawDrive
            jaw_drive=JawDrive(env.robots[0])

        def step(a):
            nonlocal obs, count
            if not continuous and count >= (a11 or 230):
                raise ValueError("step_budget")
            if scope:
                scope.step+=1
                scope.sub=0
            if d46:scope.input46=a.tolist()
            if clock and count>=10: clock.before(count,float(env.sim.data.time),a)
            if jaw_drive is None or count<10:
                obs, _, done, _ = env.step(a)
            else:
                (obs, _, done, _),jaw_log=jaw_drive.advance(a,env.step)
                if jaw_log:
                    clock.record('ora_ramp',count+1,float(env.sim.data.time),execution=key[0],
                                 jaw=jaw_log)
            count += 1
            with (priv / "trace.jsonl").open("a") as f:
                f.write(
                    json.dumps(
                        dict(
                            step=count,
                            success=bool(env.check_success()),
                            done=bool(done),
                            state=env.get_sim_state().tolist(),
                            u=a.tolist(),
                        )
                    )
                    + "\n"
                )

            if scope:scope.boundary(count)
            if clock and count>10: clock.after(count,obs,state(),cu,env.sim)

        workspace_upper=None
        if continuous:
            from r03g2_workspace import upper
            workspace_upper=upper(scope.m,scope.d)
        pulse = False
        g = -1.0
        for _ in range(10):
            step(np.r_[np.zeros(6), g])
        if scope:
            scope.finish(count,'')
            if scope.block:raise RuntimeError('reset blocked')
        for i, line in enumerate(sys.stdin):
            cmd = json.loads(line)
            if (clock or (d46 and cfg.get("r02_hand"))) and isinstance(cmd, dict) and set(cmd)=={"r02_detail"}:
                from r02_detail import render
                render(env.sim,cu,out,i,count,state(),cmd["r02_detail"])
                print("READY",i,flush=True)
                continue
            receipt=None
            dynamic=cue is not None and clock.dynamic
            shift=False
            brake=None
            watch_start=None
            if scope and cmd is not None:
                key,center,cmd=cmd
                shift=(dynamic and clock.start is None and count>=81 and 'xyz' in cmd and 'hold_steps' not in cmd and g==1)
                from rua_r06.monitoring import accept as accept_watch
                if accept_watch(cmd,legacy_transfer=shift,sensor=sensor,
                                continuous=continuous,closed=g==1,facts=scope.track.facts):
                    watch_start=count
                if shift:
                    clock.start=count
                    clock.record('transfer_begin',count,float(state()['time']),execution=key[0])
                if ('drive_steps' in cmd or 'stabilize_release' in cmd or 'release_control' in cmd or 'release_continuity' in cmd or 'continuation' in cmd) and not continuous:raise ValueError('continuous profile only')
                action=('close' if cmd['grip']==1 else 'release') if 'grip' in cmd else ('carry' if g==1 else 'move')
                if a11 and not d46:budget(a11,count,cmd)
                if "until_support" in cmd:
                    if not support_mode:raise ValueError('unsupported command')
                    from r03d_support import validate
                    validate(cmd,state(),scope.track.facts,g)
                if support_mode:
                    scope.track.until_support=cmd.get('until_support') is True
                    scope.track.landed=False
                if continuous:
                    scope.track.release_continuity=cmd.get('release_continuity')
                    if scope.track.release_continuity and (action!='release' or not scope.track.facts['supported']):
                        raise ValueError('initial table support required')
                    if scope.track.release_continuity=='supported_open':
                        from r01_a11_guard import scan,PAD
                        from r03d_support import tabletop
                        _,before=scan(scope.m,scope.d,scope.parts)
                        if not tabletop(before,scope.track.body):
                            raise ValueError('table contact identity unconfirmed')
                        scope.track.release_origin=np.array(before['tcp'])
                        scope.track.release_span=float(min(scope.m.geom_size[g,2] for g in PAD))
                scope.begin(tuple(key),action,center,count,cmd)
                if joint_diagnostic:
                    scope.joint_comparison=prepare_comparison(out,env,scope,count,cmd,action,g,pulse,joint_diagnostic)
                if sensor:
                    clock.begin_command(count,float(env.sim.data.time),key[0])
                    if signal is not None:clock.begin_action(count,action,cmd=cmd,facts=scope.track.facts)
                if load_audit=='precision' and cmd and cmd.get('until_support') is True:
                    from r03f_precision import probe_criteria
                    scope.motion_criteria=probe_criteria(cmd)
                    (out/'touch-criteria.json').write_text(json.dumps(dict(key=key,steps=count,criteria=scope.motion_criteria)))
            error = ""
            history = []
            try:
                if cmd:
                    if a11 and 'maintain' in cmd:
                        for _ in range(EXT):
                            step(np.zeros(7))
                    elif "settle" in cmd:
                        if g != -1 or cmd != {"settle": 6} or count + 6 > 230:
                            raise ValueError("invalid_sampling_window")
                        for _ in range(6):
                            step(np.r_[np.zeros(6), g])
                    elif "grip" in cmd:
                        from r01_a11_guard import reserve
                        pulse = "drive_steps" in cmd
                        updates = reserve(cmd)
                        damping=None
                        if cmd.get('stabilize_release'):
                            if not continuous or g!=1 or cmd['grip']!=-1 or not scope.track.facts['supported']:
                                raise ValueError('supported release only')
                            damping=(env.env.robots[0].controller,
                                     lambda: env.sim.data.get_site_xvelp('gripper0_grip_site'),
                                     scope.width*scope.m.opt.timestep)
                        g = float(cmd["grip"])
                        if g not in (-1, 1):
                            raise ValueError("grip")
                        if cmd.get('release_control'):
                            if cmd['release_control']!='zero_increment' or g!=-1 or not scope.track.facts['supported']:
                                raise ValueError('supported release only')
                            for _ in range(updates):
                                step(np.r_[np.zeros(6),g])
                        elif (ora_hold and jaw_anchor and g==-1 and open_anchor and
                              scope.track.facts['supported'] and damping is None):
                            clock.record('ora_hold',count,float(env.sim.data.time),execution=key[0],
                                         duration=updates,reference=state()['eef'].tolist())
                            jaw_hold(env.robots[0].controller,state,step,updates,base,surface,workspace_upper)
                        elif jaw_anchor and (g==1 or (open_anchor and scope.track.facts['supported'])):
                            from r03d_anchor import close
                            close(state,step,servo,base,surface,jaw=g,updates=updates,damping=damping,upper=workspace_upper)
                        else:
                            for _ in range(updates):
                                step(np.r_[np.zeros(6), g])
                    elif "hold_steps" in cmd:
                        # Explicit world pose maintenance, preserving the existing jaw target.
                        from r01_a11_guard import reserve
                        duration=reserve(cmd)
                        target=np.array(cmd["xyz"])
                        check(target,base,surface,upper=workspace_upper)
                        rot=R.from_quat(cmd["quat"])
                        if target.shape!=(3,) or not np.isfinite(target).all() or np.linalg.norm(target-state()["eef"])>.5:
                            raise ValueError("range")
                        servo.lag=np.zeros(3)
                        hold_start=count
                        for i_hold in range(duration):
                            s=state()
                            delta=target-s["eef"]
                            w=(rot*R.from_quat(s["quat"]).inv()).as_rotvec()
                            history.append([*s["eef"],*s["quat"]])
                            b,u=servo.propose(delta)
                            if damped_hold:
                                from r03f_damping import corrected
                                v=env.sim.data.get_site_xvelp('gripper0_grip_site')
                                dt=scope.width*scope.m.opt.timestep
                                if damped_hold=='handoff':
                                    from r03f_damping import handoff
                                    if duration!=2:raise ValueError('two intervals only')
                                    u=handoff(env.robots[0].controller,dt,v,delta,duration-i_hold)
                                else:u=corrected(env.robots[0].controller,dt,v,u)
                            prior=s["eef"].copy()
                            step(np.r_[u,np.clip(w*3.5,-.35,.35),0.])
                            servo.record(b,u,state()["eef"]-prior)
                            if continuous and loaded_clock:
                                import time
                                from r03g2_signal import poll
                                notice=poll(out,hold_start,time.monotonic_ns())
                                if notice and cue is not None:
                                    # A reply is not an endpoint. Keep the existing authorized
                                    # hold until its own convergence check permits early handoff.
                                    sample=state()
                                    if not reached(target-sample['eef'],(rot*R.from_quat(sample['quat']).inv()).as_rotvec(),scope):
                                        clock.record('defer_yield',count,float(env.sim.data.time),notice=notice)
                                        continue
                                if notice:
                                    clock.record('yield_hold',count,float(env.sim.data.time),notice=notice)
                                    break
                        final=state()
                        if not reached(target-final["eef"],(rot*R.from_quat(final["quat"]).inv()).as_rotvec(),scope):
                            error="hold_endpoint_residual"
                    else:
                        target = np.array(cmd["xyz"])
                        check(target, base, surface,upper=workspace_upper)
                        rot = R.from_quat(cmd["quat"])
                        if (
                            target.shape != (3,)
                            or not np.isfinite(target).all()
                            or np.linalg.norm(target - state()["eef"]) > 0.5
                        ):
                            raise ValueError("range")
                        servo.lag = np.zeros(3)
                        transit=None
                        if ora_level and applies(cmd,action,scope.track.facts,state(),pulse):
                            transit=Transfer(env.robots[0].controller,state(),cmd,scope.width*scope.m.opt.timestep)
                            clock.record('ora_level',count,float(env.sim.data.time),execution=key[0],
                                         binding=transit.binding)
                        elif (ora_descent and paced and scope.track.until_support and not pulse
                              and set(cmd)=={'xyz','quat','until_support'}):
                            transit=Transfer(env.robots[0].controller,state(),cmd,
                                             scope.width*scope.m.opt.timestep,descent=True)
                            clock.record('ora_descent',count,float(env.sim.data.time),execution=key[0],
                                         binding=transit.binding)
                        for j in range(54):
                            s = state()
                            delta = target - s["eef"]
                            w = (rot * R.from_quat(s["quat"]).inv()).as_rotvec()
                            history.append([*s["eef"], *s["quat"]])
                            if (
                                reached(delta,w,scope) and (brake is None or count-brake['step']>=2)
                            ):
                                break
                            if getattr(scope,'joint_comparison',None) is not None:
                                scope.joint_comparison.advance(step,g)
                                continue
                            b, u = servo.propose(delta)
                            if (directed and action=='move' and g==-1 and not pulse
                                    and brake is None and scope.track.facts.get('empty') is True
                                    and not scope.track.until_support):
                                u=directed_translation(delta,u)
                            if paced and scope.track.until_support:
                                from r03d_support import pace
                                u = pace(u)
                            angular=np.clip(w * 3.5, -0.35, 0.35)
                            if transit is not None and brake is None:
                                reference=transit.at(j,s)
                                u,angular=reference[:3],reference[3:]
                            prior = s["eef"].copy()
                            if brake is not None:
                                from r03f_damping import corrected
                                v=env.sim.data.get_site_xvelp('gripper0_grip_site')
                                u=corrected(env.robots[0].controller,scope.width*scope.m.opt.timestep,v,u)
                            command=np.r_[u, angular, 0. if pulse else g]
                            if full_lower and osc_mode.applies(action,cmd,paced=paced,pulse=pulse):
                                saturation=osc_mode.full_step(env.robots[0],step,command)
                                clock.record('full_lower',count,float(env.sim.data.time),execution=key[0],
                                             saturation=saturation)
                            else:
                                step(command)
                            servo.record(b, u, state()["eef"] - prior)
                            if 'watch_pixel' in cmd and brake is None:
                                from r04b_watchdog import observe
                                watch_observation=observe(obs['agentview_image'][::-1],cmd['watch_pixel'])
                                clock.record('watch_sample',count,float(state()['time']),execution=key[0],**watch_observation)
                                if watch_observation['changed']:
                                    # Stop tracking the old goal. Dampen toward the measured
                                    # pose under the original OSC, limits and contact guard.
                                    stop=state()
                                    target=stop['eef'].copy()
                                    check(target,base,surface,upper=workspace_upper)
                                    rot=R.from_quat(stop['quat'])
                                    brake=dict(step=count,anchor=target.tolist(),quat=stop['quat'].tolist(),**watch_observation)
                                    clock.record('revoke',count,float(stop['time']),execution=key[0],brake=brake)
                            if support_mode and scope.track.landed:
                                break
                        else:
                            # R01-05: inspect update 54 without another action.
                            final = state()
                            delta = target - final["eef"]
                            w = (rot * R.from_quat(final["quat"]).inv()).as_rotvec()
                            if not (reached(delta,w,scope)):
                                if d46:scope.post54=True
                                error = "endpoint_residual"
                        if brake is not None and count-brake['step']<2:
                            error="incomplete_brake"
            except ValueError as exc:
                error = str(exc)
            if shift:
                clock.completed=count
                if cue=='late':
                    clock.record('renderer_change_after_sample',count,float(state()['time']))
                    clock.change(env.sim,'cue')
                clock.record('transfer_end',count,float(state()['time']),execution=key[0],brake=brake,error=error)
            if watch_start is not None:
                scope.watch_result=dict(execution=key[0],start=watch_start,end=count,brake=brake)
            if scope and cmd is not None:
                if d46:scope.g=g
                receipt=scope.finish(count,error)
                if scope.block and not error:error='contact_latch'
            data = dict(
                **(dict(workspace_upper_z=workspace_upper) if continuous else {}),
                base_z=base,
                **state(),
                history=np.array(history),
                measured_qvel=env.sim.data.qvel.copy(),
                error=error,
                steps=count,
            )
            if cmd is None:
                for name in ["agentview", "robot0_eye_in_hand"]:
                    data[name] = obs[name + "_image"][::-1]
                    data[name + "_z"] = cu.get_real_depth_map(
                        env.sim, obs[name + "_depth"][::-1].squeeze()
                    )
                    data[name + "_T"] = cu.get_camera_extrinsic_matrix(env.sim, name)
                    data[name + "_K"] = cu.get_camera_intrinsic_matrix(
                        env.sim, name, 384, 384
                    )
            if cmd is None:
                if first:
                    r01_first_record.images(out,i,count,obs,data['time'])
                    if sys.argv[4:]==["--r01-v2-witness"]:
                        np.save(out/f"optical-{i}.npy",env.get_sim_state())
                surface = support(data)
            if a11:
                data["contact_facts"]=json.dumps(scope.track.facts)
                if hasattr(scope,"first_invalid_contact"):
                    data["contact_invalid"]=json.dumps(scope.first_invalid_contact)
            if receipt:data['boundary']=receipt
            if d46 and cfg.get("r02_hand"):
                from r02e_hand import boxes
                data["hand"]=json.dumps(boxes(scope.m,scope.d),allow_nan=False)
                if cfg.get("r03"):data["arm_q"]=scope.d.qpos[:7].copy()
            data["surface"] = surface
            np.savez_compressed(out / f"{i}.npz", **data)
            print("READY", i, flush=True)
    finally:
        if fixture and 1700 <= int(Path(states).parent.name) <= 1715:
            # Terminal RGB only. Physics and controller have already stopped.
            from PIL import Image
            cam = json.loads(Path(states).with_name("cameras.json").read_text())["close"]
            env.sim.model.cam_pos[idx] = cam["pos"]
            env.sim.model.cam_quat[idx] = cam["quat"]
            env.sim.model.cam_fovy[idx] = cam["fovy"]
            env.sim.forward()
            rgb = env.sim.render(camera_name="agentview", width=384, height=384)
            Image.fromarray(rgb[::-1]).save(out / "terminal17.png")
        (out / "servo.json").write_text(json.dumps(servo.log))
        if loads is not None:loads.close()
        env.close()


if __name__ == "__main__":
    from r03re_window import FLAG,CLOCK,CUES,SENSOR,DIRECTED
    from rua_r06.signal import PROFILES
    if tuple(sys.argv[4:]) in PROFILES:
        worker(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]),isolated=True,first=True,
               a11=375,d46=True,load_audit=True,continuous=True,sensor=True,directed=True,
               signal=PROFILES[tuple(sys.argv[4:])],
               ora_level='--r08f-ora-level' in sys.argv[4:],
               ora_hold='--r08f-ora-hold' in sys.argv[4:],
               ora_descent='--r08f-ora-descent' in sys.argv[4:],
               ora_ramp='--r08f-ora-ramp' in sys.argv[4:],
               full_lower='--r08f-full-lower' in sys.argv[4:],
               joint_diagnostic={('--r06-steady','--r08f-s005-joint'):'R08Y',
                                 ('--r06-steady','--r08f-f014-joint'):'R08Z'}.get(tuple(sys.argv[4:])))
        sys.exit(0)
    if sys.argv[4:] in ([FLAG],[CLOCK],[SENSOR],[DIRECTED]) or tuple(sys.argv[4:]) in CUES:
        worker(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]),isolated=True,first=True,
               a11=375,d46=True,load_audit=True,continuous=True,loaded_clock=sys.argv[4:] not in ([FLAG],[SENSOR],[DIRECTED]),cue=CUES.get(tuple(sys.argv[4:])),sensor=sys.argv[4:] in ([SENSOR],[DIRECTED]),directed=sys.argv[4:]==[DIRECTED])
        sys.exit(0)
    first = sys.argv[4:] in (["--r01-first"],["--r01-v2-witness"])
    a11={"--r01-a11-189":189,"--r01-a11-375":375}.get(sys.argv[4]) if len(sys.argv)==5 else None
    cap={'--d046-172':172,'--d046-375':375,'--fs-load-375':375,'--fs-precision-375':375,'--fs-clock-375':375,'--fs-hold-375':375,'--fs-handoff-375':375}.get(sys.argv[4]) if len(sys.argv)==5 else None
    a11=cap or a11
    first=first or bool(a11)
    worker(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]),first or sys.argv[4:]==["--r01-isolated"],first,a11,bool(cap),'precision' if sys.argv[4:]==['--fs-precision-375'] else sys.argv[4:]==['--fs-load-375'],sys.argv[4:]==['--fs-clock-375'],'handoff' if sys.argv[4:]==['--fs-handoff-375'] else sys.argv[4:]==['--fs-hold-375'])
