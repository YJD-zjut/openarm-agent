"""Assembly point for existing lab providers. Construction sends NO commands.

The caller binds concrete planning/verification/runtime providers once. No
per-stage scripts, temporary paths, operator directions, or historical PID are
required by the task loop. Hardware remains disabled by default.
"""
from pathlib import Path
from .session import Journal,TaskSession
from .executor import SkillExecutor,openarm_recipes
from .evidence import DualRGBDObserver
from .decider import GPTTaskDecider
from .openarm_backend import OpenArmBackend
from .subprocess_adapter import ExistingCommand,ExistingActuators

REQUIRED = {
 'planner':('prepare_grasp','validate_grasp','prepare_transport','prepare_place','validate_place'),
 'verifier':('grasp','place'),
 'scenes':('grasp_candidate','attach','release_candidate','confirm_release'),
}


def provider_inventory(**providers):
    return {name:{method:callable(getattr(providers.get(name),method,None)) for method in methods}
            for name,methods in REQUIRED.items()}


def build_openarm_session(directory,goal,*,root,planner,verifier,scenes,runtime_reader,
                          correction,decision_backend,clients=None,hardware_enabled=False):
    providers=provider_inventory(planner=planner,verifier=verifier,scenes=scenes)
    missing=[name+'.'+method for name,methods in providers.items() for method,ok in methods.items() if not ok]
    if missing:raise ValueError('providers_not_connected:'+','.join(missing))
    if not callable(runtime_reader) or not callable(correction):
        raise ValueError('runtime_reader_and_existing_correction_adapter_required')
    if clients is None:
        from openarm_agent.observation_client import ObservationClient
        clients={c:ObservationClient(camera=c,rgbd=True) for c in ('d415','d435')}
    directory=Path(directory);journal=Journal(directory,goal)
    commands=ExistingCommand(root,directory/'execution')
    actuators=ExistingActuators(commands,runtime_reader,correction,
        plan_validator=getattr(planner,'revalidate_motion',None))
    backend=OpenArmBackend(planner=planner,actuators=actuators,verifier=verifier,scenes=scenes)
    executor=SkillExecutor(journal,openarm_recipes(backend),hardware_enabled=hardware_enabled)
    observer=DualRGBDObserver(directory/'evidence',clients,robot_reader=runtime_reader,
                              scene_reader=scenes.backend.read)
    decider=GPTTaskDecider(decision_backend)
    journal.event('adapter_configuration',{'providers':providers,
        'hardware_enabled':hardware_enabled,'fallback_mock':False})
    return TaskSession(journal,observer,decider,executor)


def assemble_openarm_session(directory,goal,*,root,node,model,runtime_reader,
        camera_geometry,grasp_config,place_options,planning_settings,scene_manifest,
        frozen_config,frozen_binary,acceptance,decision_backend,hardware_enabled=False):
    """Concrete existing-provider wiring, done once at task startup, not per phase.

No service requests or hardware actions during assembly. Call run_manipulation
only after appropriate commissioning; this development round uses replay only.
"""
    import json
    from scene.manager import SceneManager
    from scene.ros_backend import MoveItSceneBackend
    from .geometry import SessionGeometry
    from .planning import SessionPlanner
    from .moveit_port import MoveItPlanningPort
    from .verification import SessionVisionVerifier
    from .subprocess_adapter import ExistingFrozenCorrection
    directory=Path(directory)
    manifest=json.loads(Path(scene_manifest).read_text())
    scene_backend=MoveItSceneBackend(node,timeout_sec=planning_settings['service_timeout_s'])
    scenes=SceneManager(scene_backend,directory/'scene_state.json',manifest['protected'],
                        aliases={'lifted_red_block':goal['object_id']})
    import numpy as np
    from scipy.spatial.transform import Rotation
    world_frame=model.robot.get_root();world_base=np.eye(4);link=model.base_link
    while link!=world_frame:
        joint=next(j for j in model.robot.joints if j.child==link)
        if joint.joint_type!='fixed':raise ValueError('model_base_to_world_is_not_fixed')
        step=np.eye(4)
        if joint.origin is not None:
            step[:3,3]=joint.origin.xyz or [0,0,0]
            step[:3,:3]=Rotation.from_euler('xyz',joint.origin.rpy or [0,0,0]).as_matrix()
        world_base=step@world_base;link=joint.parent
    geometry=SessionGeometry(grasp_config,camera_geometry,world_frame=world_frame,
                              place_options=place_options,world_from_base=world_base)
    port=MoveItPlanningPort(node,model,directory/'planning',planning_settings)
    planner=SessionPlanner(geometry,scenes,port)
    verifier=SessionVisionVerifier(scenes,tcp_link='openarm_right_hand_tcp',touch_links=[
        'openarm_right_hand','openarm_right_hand_tcp','openarm_right_right_finger','openarm_right_left_finger'],
        object_locator=geometry.observed_object)
    correction=ExistingFrozenCorrection(root,directory/'execution',model,runtime_reader,
        config=frozen_config,binary=frozen_binary,acceptance=acceptance)
    session=build_openarm_session(directory,goal,root=root,planner=planner,verifier=verifier,
        scenes=scenes,runtime_reader=runtime_reader,correction=correction,
        decision_backend=decision_backend,hardware_enabled=hardware_enabled)
    session.providers={'geometry':geometry,'planning':port,'scenes':scenes,
                       'planner':planner,'verifier':verifier}
    return session
