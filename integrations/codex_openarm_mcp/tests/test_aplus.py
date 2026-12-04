"""A+ offline contracts. No ROS node, API request or physical execution."""
from unittest.mock import Mock,patch
from types import SimpleNamespace
import json
import pytest
from openarm_mcp.run_context import RunContext
from openarm_mcp.snapshot_store import SnapshotStore
from openarm_mcp.errors import AdapterError


def fixture():
    store=SnapshotStore();sid=store.put({'d435':{'source':'mock','revision':'w1'},'d415':{'source':'mock','revision':'g1'}})
    return store,sid,RunContext(store)


def test_reference_defaults_do_not_forge_readiness_or_refresh_time():
    store,sid,ctx=fixture();args=ctx.resolve('prepare_skill_execution',{'skill':'grasp','assessment':{'target_still_applicable':None,'reason':'unknown'}})
    assert args['snapshot_id']==sid and args['assessment']['revisions']=={'d435':'w1','d415':'g1'}
    assert 'grasp_ready' not in args['assessment'] and args['assessment']['target_still_applicable'] is None
    assert ctx.resolve('get_available_skills',{})['snapshot_id']==sid


def test_only_current_session_prepared_bundle_default_and_consumed_on_return():
    store,sid,ctx=fixture()
    with pytest.raises(AdapterError):ctx.resolve('execute_skill',{'skill':'grasp'})
    ctx.record('prepare_skill_execution',{'snapshot_id':sid},{'status':'prepared','result':{'skill':'grasp','bundle_id':'new'}})
    assert ctx.resolve('execute_skill',{'skill':'grasp'})['bundle_id']=='new'
    ctx.record('execute_skill',{'skill':'grasp'},{'status':'unknown'})
    with pytest.raises(AdapterError):ctx.resolve('execute_skill',{'skill':'grasp'})


def test_preview_identical_request_cached_but_strategy_change_misses():
    from openarm_mcp.grasp_preview import GraspPreview
    g=object.__new__(GraspPreview);g.request_cache={};g.previews={};g.store=Mock()
    def make(name,args):
        g.previews['p']=({},[])
        return {'candidate_generated':True,'preview_id':'p','valid':True}
    g._call=Mock(side_effect=make)
    args={'snapshot_id':'a','strategy':'auto','camera_name':'d415','object_id':'red_cube','bbox_1000':[1,1,50,50]}
    g.call('prepare_grasp_preview',args)
    assert g.call('prepare_grasp_preview',args)['reused_preview']
    assert g._call.call_count==1
    g.call('prepare_grasp_preview',{**args,'strategy':'side'})
    assert g._call.call_count==2


def test_missing_rgbd_is_uncertain_not_success():
    from openarm_mcp.lift_verification import evidence
    r=evidence({'snapshot_id':'b','frames':{}},{'snapshot_id':'a','frames':{}})
    assert r['result']=='uncertain' and len(r['missing'])==4


def test_advertised_schemas_have_deterministic_reference_defaults():
    import asyncio
    from openarm_mcp.server import create_server
    from openarm_mcp.observation_tools import ObservationTools
    from openarm_mcp.skill_execution import SkillExecution
    async def check():
        server=create_server(ObservationTools(),skill_execution=SkillExecution())
        tools=(await server.get_request_handler('tools/list').handler(None,None)).tools
        prep=next(t for t in tools if t.name=='prepare_skill_execution')
        assert 'snapshot_id' not in prep.input_schema['required']
        assert 'revisions' not in prep.input_schema['properties']['assessment']['required']
        assert prep.input_schema['allOf'][0]['then']['properties']['assessment']['required']==['grasp_ready','two_jaw_geometry_verified','concrete_blockers']
        assert next(t for t in tools if t.name=='execute_skill').input_schema['required']==['skill']
    asyncio.run(check())
