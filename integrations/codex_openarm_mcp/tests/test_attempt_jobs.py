import asyncio
import pytest
from mcp import types
from openarm_mcp.attempt_jobs import AttemptJobs
from openarm_mcp.errors import AdapterError


def test_query_and_repeat_do_not_restart(tmp_path):
    async def run():
        jobs=AttemptJobs(tmp_path)
        gate=asyncio.Event()
        calls=[]
        async def operation():
            calls.append(1)
            await gate.wait()
            return types.CallToolResult(content=[],structured_content={'status':'completed'})
        identity='a'*32
        assert jobs.start(identity,operation)['status']=='running'
        await asyncio.sleep(0)
        assert jobs.start(identity,operation)['status']=='running'
        with pytest.raises(AdapterError):jobs.start('b'*32,operation)
        gate.set()
        await jobs.tasks[identity]
        assert jobs.status(identity)['status']=='finished'
        assert jobs.start(identity,operation)['status']=='finished'
        assert calls==[1]
    asyncio.run(run())


def test_lost_owner_is_unknown_and_not_replayed(tmp_path):
    jobs=AttemptJobs(tmp_path)
    jobs.save('a'*32,{'status':'running','attempt_id':'a'*32})
    assert jobs.status('a'*32)['failure_type']=='owner_unavailable_no_replay'
    assert jobs.start('a'*32,None)['status']=='stopped'


def test_bounded_wait_and_cancelled_query_never_cancel_execution(tmp_path):
    async def run():
        jobs=AttemptJobs(tmp_path);gate=asyncio.Event();calls=[]
        async def operation():
            calls.append(1);await gate.wait()
            return types.CallToolResult(content=[],structured_content={'status':'completed'})
        identity='d'*32;jobs.start(identity,operation)
        assert (await jobs.wait(identity,.001))['status']=='running'
        waiter=asyncio.create_task(jobs.wait(identity,60));await asyncio.sleep(0);waiter.cancel()
        with pytest.raises(asyncio.CancelledError):await waiter
        assert not jobs.tasks[identity].cancelled()
        gate.set();assert (await jobs.wait(identity,1))['status']=='finished'
        assert calls==[1]
    asyncio.run(run())
