"""Pure geometry regressions. No ROS, model API, cameras or motion."""
import importlib.util
import json
import sys
from pathlib import Path
import numpy as np
import pytest
from scipy.spatial.transform import Rotation

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'src'))
from planning.grasp_frames import grasp_candidates
from openarm_mcp.grasp_preview import validate_geometry_source,SEALED
from openarm_mcp.errors import AdapterError


def scene(heading=31.,tilt=0.,anisotropy=1.01,rect=False):
    rotation=Rotation.from_euler('zy',[heading,tilt],degrees=True).as_matrix()
    x,y,z=rotation.T;center=np.array([.3,-.1,.4]);a=.035 if rect else .025;b=.025
    foot=[center-x*a-y*b,center+x*a-y*b,center+x*a+y*b,center-x*a+y*b]
    surface={'top_center_base_m':center.tolist(),'normal_base':z.tolist(),'major_axis_base':x.tolist(),
             'anisotropy':anisotropy,'length_m':2*a,'width_m':2*b,'footprint_base_m':np.array(foot).tolist()}
    cfg={'object_height_m':.05,'object_dimensions_m':[2*a,2*b,.05],
         'pregrasp_clearance_above_top_m':.055,'lift_distance_m':.105,
         'approach_axis_tcp':[0,0,1],'closing_axis_tcp':[0,1,0],
         'contact_center':{'translation_tcp_m':[0,0,.0134202646484],'source':'urdf_derived','verified':False}}
    now=np.eye(4);now[:3,:3]=Rotation.from_euler('xyz',[26,-17,73],degrees=True).as_matrix()
    return surface,cfg,now


@pytest.mark.parametrize('mode,count',[('top_down',4),('side',8),('oblique',24),('auto',36)])
@pytest.mark.parametrize('heading',[-47.,0.,31.])
@pytest.mark.parametrize('tilt',[0.,12.])
@pytest.mark.parametrize('rect',[False,True])
@pytest.mark.parametrize('other_tool_axes',[False,True])
def test_every_family_has_pads_parallel_to_an_actual_box_face_pair(mode,count,heading,tilt,rect,other_tool_axes):
    s,cfg,now=scene(heading,tilt,rect=rect)
    if other_tool_axes:cfg.update(approach_axis_tcp=[1,0,0],closing_axis_tcp=[0,0,1])
    rows,_=grasp_candidates(s,cfg,now,mode);assert len(rows)==count
    foot=np.array(s['footprint_base_m']);up=np.array(s['normal_base'])
    # Independently derive side-face normals from the actual footprint edges.
    edges=[foot[1]-foot[0],foot[2]-foot[1]]
    normals=[np.cross(edge,up)/np.linalg.norm(np.cross(edge,up)) for edge in edges]
    for row in rows:
        R=np.array(row['rotation_base_tcp']);closing=R@np.array(cfg['closing_axis_tcp'])
        assert max(abs(closing@n) for n in normals)==pytest.approx(1.,abs=1e-12)
        np.testing.assert_allclose(R@cfg['approach_axis_tcp'],row['approach_axis_base'],atol=1e-12)
        for phase,pose in row['key_tcp_poses'].items():
            pose=np.array(pose);np.testing.assert_allclose(pose[:3,:3],R,atol=1e-12)
            np.testing.assert_allclose(pose[:3,3]+R@cfg['contact_center']['translation_tcp_m'],row['contact_centers_base_m'][phase],atol=1e-12)
        assert min(abs(row['object_width_m']-d) for d in cfg['object_dimensions_m'][:2])<1e-10
        assert row['face_alignment']['parallelism_error_deg']<1e-10
        assert not row['face_alignment']['physical_pad_geometry_verified']
        assert not row['execution_authorized']


def rotations(rows):return {tuple(np.round(np.array(c['rotation_base_tcp']).ravel(),10)) for c in rows}


def test_square_current_wrist_yaw_only_ranks_face_valid_candidates():
    s,cfg,now=scene();a,_=grasp_candidates(s,cfg,now,'top_down')
    other=now.copy();other[:3,:3]=Rotation.from_euler('xyz',[-70,21,-18],degrees=True).as_matrix()
    b,_=grasp_candidates(s,cfg,other,'top_down')
    assert rotations(a)==rotations(b)
    x=np.array(s['major_axis_base']);z=np.array(s['normal_base'])
    for axis in [x,-x,np.cross(z,x),-np.cross(z,x)]:
        s['major_axis_base']=axis.tolist();c,_=grasp_candidates(s,cfg,now,'top_down')
        assert rotations(c)==rotations(a)


def test_missing_face_direction_does_not_fall_back_to_arbitrary_wrist_yaw():
    s,cfg,now=scene();s['major_axis_base']=s['normal_base']
    with pytest.raises(ValueError):grasp_candidates(s,cfg,now,'top_down')


def test_oblique_and_side_pose_values_remain_the_sealed_algorithm():
    path=SEALED/'src/planning/grasp_frames.py'
    spec=importlib.util.spec_from_file_location('sealed_grasp_frames_comparison',path)
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    for tilt in [0.,12.]:
        s,cfg,now=scene(tilt=tilt)
        for mode in ('side','oblique'):
            before,_=old.grasp_candidates(s,cfg,now,mode);after,_=grasp_candidates(s,cfg,now,mode)
            assert len(before)==len(after)
            for a,b in zip(before,after):
                for phase in ('pregrasp','grasp','lift'):
                    np.testing.assert_allclose(a['key_tcp_poses'][phase],b['key_tcp_poses'][phase],atol=1e-12)


def test_source_integrity_only_permits_explicit_approved_file_hash():
    approvals=json.loads((ROOT/'integrations/codex_openarm_mcp/approved_geometry_sources.json').read_text())
    path='planning/grasp_frames.py';current=(ROOT/'src'/path).read_bytes();sealed=(SEALED/'src'/path).read_bytes()
    validate_geometry_source(path,current,sealed,approvals)
    for changed_path,changed,sealed_source,record in [(path,current+b'\n',sealed,approvals),
            (path,current,sealed,{}),('controllers/serial_chain_kinematics.py',current,sealed,approvals)]:
        with pytest.raises(AdapterError):validate_geometry_source(changed_path,changed,sealed_source,record)
