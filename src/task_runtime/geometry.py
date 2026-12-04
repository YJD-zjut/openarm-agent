"""Bind existing grasp/place geometry to archived session snapshots.
No robot I/O, calibration changes or new physical acceptance thresholds.
"""
from datetime import datetime
from pathlib import Path
import numpy as np
from openarm_agent.bridge import RobotSnapshot
from openarm_agent.grasp_preparation import GraspPreparer
from openarm_agent.place_preparation import PlacePreparer
from scene.manager import pose


class SessionGeometry:
    def __init__(self, grasp_config, camera_geometry, *, world_frame, place_options, world_from_base=None):
        self.config,self.camera_geometry=grasp_config,camera_geometry
        self.world_frame,self.place_options=world_frame,dict(place_options)
        self.world_from_base=np.eye(4) if world_from_base is None else np.asarray(world_from_base,float)
        self.grasp_preparer=GraspPreparer(grasp_config,camera_geometry)
        self.place_preparer=PlacePreparer(camera_geometry)

    def snapshot(self,state,camera):
        frame=state['observation']['frames'][camera]
        return RobotSnapshot(revision=frame['revision'],captured_at=datetime.fromisoformat(frame['captured_at']),
            robot_state=frame['robot_state'],images={camera:Path(frame['image']).read_bytes()},
            detections=[],camera_id=camera,tcp_fk=frame['tcp_fk'] or {'T_base_tcp':state['robot']['T_base_tcp']},
            depth_images={camera:Path(frame['depth']).read_bytes()})

    def grasp(self,state,parameters):
        camera=parameters.get('camera_id','d415');snapshot=self.snapshot(state,camera)
        selection={'target_id':parameters.get('semantic_target_id',state['goal'].get('semantic_target_id',state['goal']['object_id'])),
            'bbox_1000':parameters['bbox_1000'],'shape_hint':parameters.get('shape_hint','box'),
            'grasp_mode':parameters.get('grasp_strategy','auto')}
        preview=self.grasp_preparer.prepare(snapshot,selection)
        if preview['status']!='preview':return preview,None
        s=preview['surface'];z=np.asarray(s['normal_base'],float);z/=np.linalg.norm(z)
        x=np.asarray(s['major_axis_base'],float);x-=z*(x@z);x/=np.linalg.norm(x)
        t=np.eye(4);t[:3,:3]=np.c_[x,np.cross(z,x),z]
        t[:3,3]=np.array(s['top_center_base_m'])-self.config['object_height_m']/2*z
        obj={'id':state['goal']['object_id'],'header':{'frame_id':self.world_frame},'pose':pose(self.world_from_base@t),
             'primitives':[{'type':1,'dimensions':list(self.config['object_dimensions_m'])}],
             'primitive_poses':[pose(np.eye(4))],'operation':0}
        return preview,obj

    def place(self,state,parameters):
        camera=parameters.get('camera_id','d415');snapshot=self.snapshot(state,camera)
        oid=state['goal']['object_id'];local=state['objects'][oid]['tcp_object']
        selection={'revision':snapshot.revision,'destination_id':state['goal']['destination_id'],
                   'polygon_1000':parameters['polygon_1000']}
        return self.place_preparer.prepare(snapshot,selection,tcp_object=local,
            object_dimensions=self.config['object_dimensions_m'],**self.place_options)

    def observed_object(self,state,assessment):
        result,obj=self.grasp(state,assessment)
        return obj if result['status']=='preview' else None
