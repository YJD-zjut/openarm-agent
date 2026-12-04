"""Mock execution dispatch + actual stdio rejection; zero hardware calls."""
import asyncio
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from openarm_mcp.skill_execution import SkillExecution,ROOT
from openarm_mcp.errors import AdapterError
from openarm_mcp.contracts import execution_process_scope

@pytest.mark.parametrize('args',[{}, {'skill':'unregistered_motion','bundle_id':'a'},
 {'skill':'approach','bundle_id':'../x'}, {'skill':'approach','bundle_id':'x','command':'anything'},
 {'skill':'approach','bundle_id':False}])
def test_model_cannot_supply_commands_or_unregistered_skills(args):
    with pytest.raises(AdapterError):SkillExecution().call(args)


def test_default_never_passes_execute_and_armed_only_fixed_runner():
    for armed in (False,True):
        with patch('openarm_mcp.skill_execution.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=json.dumps({'status':'fixture'}))) as run:
            SkillExecution(armed=armed).call({'skill':'approach','bundle_id':'prepared1'})
            argv=run.call_args.args[0]
            assert argv[:2]==['/usr/bin/python3',str(ROOT/'integrations/codex_openarm_mcp/execution_worker/runner.py')]
            assert ('--execute' in argv)==armed


def test_process_scope_not_general_shell_permission():
    with pytest.raises(AdapterError):
        with execution_process_scope(('/bin/bash','-c','echo anything')):pass


def test_only_original_graph_admitted_live_bundle(tmp_path):
    import sys
    spec=importlib.util.spec_from_file_location('fixed_worker',ROOT/'integrations/codex_openarm_mcp/execution_worker/runner.py')
    worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
    directory=tmp_path/'test';directory.mkdir()
    manifest={'skill':'approach','source':'current_robot_planning','replay':False,
              'phase':'global','evidence':{},'driver_pid':1,'revision':'r'}
    (directory/'bundle.json').write_text(json.dumps(manifest))
    with patch.object(worker,'BASE',tmp_path):
        result=worker.run('test','approach',execute=False)
    assert result['status']=='rejected'
    assert result['failure_reason']=='original_skill_graph_rejected'
    assert not (directory/'mcp_execution_claim.json').exists()


def test_real_stdio_disarmed_tool_discovery_and_no_bundle_rejection():
    async def scenario():
        params=StdioServerParameters(command=str(ROOT/'integrations/codex_openarm_mcp/.venv/bin/python'),args=['-I','-B','-m','openarm_mcp.server','--skill-execution'])
        async with stdio_client(params) as io:
            async with ClientSession(*io) as s:
                await s.initialize();catalog=await s.list_tools()
                assert 'execute_skill' in [t.name for t in catalog.tools]
                r=await s.call_tool('execute_skill',{'skill':'approach','bundle_id':'nonexistent_acceptance_bundle'})
                assert r.is_error
                assert r.structured_content['status']=='rejected'
                assert not r.structured_content['mcp_execution_armed']
                assert not (await s.call_tool('get_adapter_status',{})).is_error
    asyncio.run(scenario())


def test_mock_full_dispatch_uses_original_executor_and_records_actual_result(tmp_path):
    import hashlib,sys
    spec=importlib.util.spec_from_file_location('fixed_worker_mock',ROOT/'integrations/codex_openarm_mcp/execution_worker/runner.py')
    worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
    directory=tmp_path/'prepared';directory.mkdir()
    files={'plan':{'planning_only':True},'goal':{},'review':{'target_revision':'r'}}
    for k,v in files.items():(directory/(k+'.json')).write_text(json.dumps(v))
    manifest={'skill':'approach','source':'current_robot_planning','replay':False,
      'phase':'prepared','evidence':{'current_geometry_ready':True,'path_reviewed':True},
      'driver_pid':123,'revision':'r','sha256':{k:hashlib.sha256((directory/(k+'.json')).read_bytes()).hexdigest() for k in files}}
    (directory/'bundle.json').write_text(json.dumps(manifest))
    original=SimpleNamespace(validate_files=lambda args: (None,{}))
    calls=[]
    def command(argv,**kwargs):
        calls.append(argv)
        assert Path(argv[1])==ROOT/'scripts/execute_moveit_then_pose6d.py'
        assert '--execute' in argv
        (directory/'execution/result.json').write_text(json.dumps({'success':True,'arrival':{'arrived':True}}))
        return SimpleNamespace(returncode=0)
    with patch.object(worker,'BASE',tmp_path),patch.dict(sys.modules,{'execute_moveit_then_pose6d':original, 'observation_pose':SimpleNamespace(require_local_preparation=lambda manifest: None,write_receipt=lambda *args: {})}):
        dry=worker.run('prepared','approach',execute=False,command=command)
        assert dry['status']=='validated_not_executed' and not calls
        result=worker.run('prepared','approach',execute=True,command=command)
        assert result['status']=='succeeded' and result['motion_completed']
        assert not result['object_grasp_confirmed'] and not result['task_success']
        repeated=worker.run('prepared','approach',execute=True,command=command)
        assert repeated['status']!='succeeded' and len(calls)==1


def test_default_readonly_server_still_does_not_expose_execute_skill():
    from openarm_mcp.server import dispatch_tool
    assert dispatch_tool('execute_skill',{'skill':'approach','bundle_id':'a'}).is_error
