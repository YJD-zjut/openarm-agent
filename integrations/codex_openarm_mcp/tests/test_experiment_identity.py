"""Persistent trial cursors, same global operation lock; no robot."""
import asyncio,json
from unittest.mock import Mock
import pytest
from mcp import types
from openarm_mcp.attempt_jobs import AttemptJobs
from openarm_mcp.errors import AdapterError


def result(status='needs_agent_decision',**kw):
    return types.CallToolResult(content=[],structured_content={'status':status,**kw})


def test_new_trial_does_not_inherit_finished_legacy_parameter_error(tmp_path,monkeypatch):
    async def run():
        monkeypatch.delenv('OPENARM_EXPERIMENT_ID',raising=False)
        legacy=AttemptJobs(tmp_path)
        async def bad():return result('stopped',failure_type='invalid_attempt_skill')
        old=legacy.start_or_get(None,bad);await legacy.wait(seconds=1)
        monkeypatch.setenv('OPENARM_EXPERIMENT_ID','e2_001')
        current=AttemptJobs(tmp_path);calls=[]
        async def work():calls.append(1);return result()
        new=current.start_or_get(None,work);await current.wait(seconds=1)
        assert new['attempt_id']!=old['attempt_id'] and new['task_id']=='e2_001'
        assert legacy.status(old['attempt_id'])['result']['structured_content']['failure_type']=='invalid_attempt_skill'
        assert current.status(old['attempt_id'])['attempt_id']==old['attempt_id']
        assert (tmp_path/'current.json').exists() # legacy cursor and records preserved
        restarted=AttemptJobs(tmp_path)
        assert restarted.start_or_get(None,work)['attempt_id']==new['attempt_id']
        assert calls==[1]
    asyncio.run(run())


def test_successor_edges_do_not_alias_between_trials(tmp_path,monkeypatch):
    async def run():
        async def work():return result()
        ids=[]
        for trial in ('trial_A','trial_B'):
            monkeypatch.setenv('OPENARM_EXPERIMENT_ID',trial);jobs=AttemptJobs(tmp_path)
            first=jobs.start_or_get(None,work);await jobs.wait(seconds=1)
            second=jobs.start_or_get(None,work,after_operation=1);await jobs.wait(seconds=1)
            assert second['operation_number']==2 and second['task_id']==trial
            ids.append(second['attempt_id'])
            assert jobs.start_or_get(None,work,after_operation=1)['attempt_id']==second['attempt_id']
        assert ids[0]!=ids[1]
    asyncio.run(run())


@pytest.mark.parametrize('status',['running','unknown'])
def test_trial_boundary_does_not_bypass_global_active_or_unknown(tmp_path,monkeypatch,status):
    async def run():
        gate=asyncio.Event();calls=[]
        monkeypatch.setenv('OPENARM_EXPERIMENT_ID','old_trial');old=AttemptJobs(tmp_path)
        async def work():
            calls.append(1)
            if status=='running':await gate.wait()
            return result('unknown' if status=='unknown' else 'needs_agent_decision',motion_attempted=True)
        first=old.start_or_get(None,work);await asyncio.sleep(0)
        if status=='unknown':await old.wait(seconds=1)
        monkeypatch.setenv('OPENARM_EXPERIMENT_ID','new_trial');new=AttemptJobs(tmp_path)
        assert new.start_or_get(None,work)['attempt_id']==first['attempt_id']
        with pytest.raises(AdapterError):new.start('b'*32,work)
        assert not new.cursor.exists() and calls==[1]
        gate.set();await old.wait(seconds=1)
    asyncio.run(run())


def test_launcher_task_scope_rejects_path_injection(tmp_path,monkeypatch):
    monkeypatch.setenv('OPENARM_EXPERIMENT_ID','../other')
    with pytest.raises(AdapterError,match='stable launcher'):AttemptJobs(tmp_path)
