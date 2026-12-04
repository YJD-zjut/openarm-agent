"""Offline geometry tests; thresholds are not commissioned execution gates."""
from copy import deepcopy
from pathlib import Path
import sys
import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'offline'))
from support_pose import generate_support_candidate
from openarm_mcp.grasp_preview import preload_geometry
preload_geometry()


def inputs(height=.05):
    x,y=np.meshgrid(np.linspace(-.025,.025,31),np.linspace(-.025,.025,31))
    points=np.c_[x.ravel(),y.ravel(),np.full(x.size,height)]
    s={'top_center_base_m':[0,0,height],'normal_base':[0,0,1],'major_axis_base':[1,0,0],
       'footprint_base_m':[[-.025,-.025,height],[.025,-.025,height],[.025,.025,height],[-.025,.025,height]],'length_m':.05,'width_m':.05}
    return s,points,{'normal':[0,0,1],'offset_d':0}


def test_support_relation_required_and_original_not_mutated():
    s,p,plane=inputs();saved=deepcopy(s)
    r=generate_support_candidate(s,p,plane,support_evidence={})
    assert not r['accepted'] and r['rejection_reasons']==['support_relation_unestablished']
    assert s==saved


def test_valid_candidate_grounded_not_arbitrary_z_shift():
    s,p,plane=inputs();saved=deepcopy(s)
    r=generate_support_candidate(s,p,plane,support_evidence={'resting_on_table':True,'source':'synthetic test'})
    assert r['accepted'] and not r['execution_authorized']
    assert abs(r['support_bottom_min_signed_mm'])<1e-10
    assert s==saved and r['original_surface']==saved
    assert np.allclose(r['support_surface']['normal_base'],plane['normal'])
    assert r['metrics']['support_top_plane_rms_mm']<1e-10


@pytest.mark.parametrize('height',[.02,.08,.12])
def test_visual_conflict_or_non_tabletop_target_rejected(height):
    s,p,plane=inputs(height)
    r=generate_support_candidate(s,p,plane,support_evidence={'resting_on_table':True,'source':'test'})
    assert not r['accepted'] and r['support_surface'] is None


def test_sparse_or_wrong_dimension_rejected():
    s,p,plane=inputs()
    for pts in (p[:10],p*3):
        r=generate_support_candidate(s,pts,plane,support_evidence={'resting_on_table':True,'source':'test'})
        assert not r['accepted']


def test_oblique_support_plane_is_exact_without_changing_tangential_location():
    from scipy.spatial.transform import Rotation
    s,p,plane=inputs();r=Rotation.from_euler('xy',[4,3],degrees=True).as_matrix();shift=np.array([.2,-.1,.3])
    points=p@r.T+shift
    s['top_center_base_m']=(np.array(s['top_center_base_m'])@r.T+shift).tolist()
    s['normal_base']=r[:,2].tolist();s['major_axis_base']=r[:,0].tolist()
    s['footprint_base_m']=(np.array(s['footprint_base_m'])@r.T+shift).tolist()
    n=r[:,2];d=-float(n@shift)
    report=generate_support_candidate(s,points,{'normal':n.tolist(),'offset_d':d},support_evidence={'resting_on_table':True,'source':'synthetic oblique plane'})
    assert report['accepted']
    assert abs(report['support_bottom_min_signed_mm'])<1e-9
    assert abs(report['support_bottom_max_signed_mm'])<1e-9
