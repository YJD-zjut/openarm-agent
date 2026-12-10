"""Compare real old/new perform() on synthetic receipt/scene fixtures, no robot.
Uses the actual committed baseline source; actuator/MoveIt ports are mocks.
"""
import hashlib,json,subprocess,sys,tempfile,types
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'external/openarm_agent'),
    str(ROOT/'integrations/codex_openarm_mcp/src'),str(ROOT/'integrations/codex_openarm_mcp/execution_worker'),
    str(ROOT/'integrations/codex_openarm_mcp/tests')]
import pytest
from test_basic_actions import fixture,motion
from test_carry_receipt_binding import record,snapshot
import basic_actions
import openarm_mcp.stage_evidence as stage
BASELINE='daf96db911a58c515c82d0d397175350f132b60f'
path='integrations/codex_openarm_mcp/execution_worker/basic_actions.py'
old_source=subprocess.check_output(['git','show',BASELINE+':'+path],cwd=ROOT).decode()
old=types.ModuleType('baseline_basic_actions');old.__file__=str(ROOT/path)
exec(compile(old_source,old.__file__,'exec'),old.__dict__)
rows=[]
for scenario in ('contact_then_empty','release_pending_after_arrival','old_snapshot_with_attachment','valid_contact_carry'):
    with tempfile.TemporaryDirectory() as temp,pytest.MonkeyPatch.context() as mp:
        tmp=Path(temp);attached=[]
        if scenario in ('old_snapshot_with_attachment','valid_contact_carry'):
            attached=[{'link_name':'openarm_right_hand_tcp','object':{'id':'fixture_cube'}}]
        kw=fixture(tmp,mp,attached);old.MARKER=stage.GENERAL;old.ROOT=tmp
        record(tmp,outcome='opening_sequence_finished' if scenario=='release_pending_after_arrival' else 'contact_candidate',release=scenario=='release_pending_after_arrival')
        if scenario=='release_pending_after_arrival':
            receipt=tmp/'integrations/codex_openarm_mcp/runtime/observation_stage.json'
            receipt.parent.mkdir(parents=True);receipt.write_text(json.dumps({'completed_unix_ns':250}))
        request=motion()
        if attached:request['assessment']['holding_state']='candidate'
        before=old.perform(request,**kw)
        old_calls=kw['actuators'].transport.call_count
        kw['actuators'].transport.reset_mock();kw['port']._prepare_pose.reset_mock()
        after=basic_actions.perform(request,snapshot=snapshot(150 if scenario=='old_snapshot_with_attachment' else 300),**kw)
        rows.append({'scenario':scenario,'baseline_status':before['status'],
            'baseline_mock_actuator_calls':old_calls,'patched_status':after['status'],
            'patched_failure':after.get('failure_type'),'patched_mock_actuator_calls':kw['actuators'].transport.call_count,
            'patched_planning_calls':kw['port']._prepare_pose.call_count})
output={'baseline':BASELINE,'baseline_source_sha256':hashlib.sha256(old_source.encode()).hexdigest(),
    'patched_source_sha256':hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),
    'scope':'Actual old/new production functions, SYNTHETIC events and MOCK MoveIt/actuators. No physical trial, motion or safety claim.',
    'robot_commands':0,'cases':rows}
(ROOT/'docs/v25_validation/RECEIPT_REPLAY.json').write_text(json.dumps(output,indent=2)+'\n')
for row in rows:print(row)
