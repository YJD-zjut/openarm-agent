from openarm_mcp.continuous_attempt import run_attempt


def test_attempt_stops_at_first_semantic_gate():
    executed = []
    out = run_attempt(
        start_bundle="approach_bundle",
        prepare=lambda *args: "next_bundle",
        execute=lambda skill, bundle: executed.append((skill, bundle)) or
            {"status": "succeeded", "skill": skill},
        assess=lambda skill, receipt: {"auto": False, "reason": "fresh_visual_review"},
    )
    assert out["status"] == "needs_agent_decision"
    assert executed == [("approach", "approach_bundle")]


def test_attempt_advances_only_when_gate_is_explicitly_true():
    executed = []
    out = run_attempt(
        start_bundle="a",
        prepare=lambda skill, parent, receipt: {"visual_align": "v", "grasp": "g", "lift": "l"}[skill],
        execute=lambda skill, bundle: executed.append(skill) or {"status": "succeeded", "skill": skill},
        assess=lambda skill, receipt: {"auto": True},
    )
    assert out["status"] == "needs_agent_decision"
    assert executed == ["approach", "visual_align", "grasp", "lift"]


def test_unknown_receipt_is_stopped_without_retry():
    calls = []
    out = run_attempt(
        start_bundle="a", prepare=lambda *args: "b",
        execute=lambda skill, bundle: calls.append(skill) or {"status": "unknown", "skill": skill},
        assess=lambda *args: {"auto": True},
    )
    assert out["status"] == "stopped"
    assert calls == ["approach"]


def test_rejected_approach_never_prepares_or_executes_next_stage():
    calls = []
    def forbidden(*args):
        raise AssertionError('failed stage must end this attempt')
    result = run_attempt(start_bundle='a', prepare=forbidden, assess=forbidden,
        execute=lambda skill, bundle: calls.append(skill) or
            {'status': 'rejected', 'skill': skill, 'failure_reason': 'collision'})
    assert result['status'] == 'needs_agent_decision'
    assert result['completed_skills'] == []
    assert calls == ['approach']


def test_missing_gate_is_unknown_not_permission():
    result = run_attempt(start_bundle='a', prepare=lambda *args: 'b',
        execute=lambda skill, bundle: {'status': 'succeeded', 'skill': skill},
        assess=lambda *args: None)
    assert result['status'] == 'needs_agent_decision'
    assert result['completed_skills'] == ['approach']


def test_resume_skips_completed_motion():
    calls=[]
    result=run_attempt(start_bundle='fresh_grasp',completed_skills=['approach','visual_align'],
        prepare=lambda *args:'fresh_lift',
        execute=lambda skill,bundle:calls.append((skill,bundle)) or {'status':'succeeded','skill':skill},
        assess=lambda *args:{'auto':True})
    assert calls==[('grasp','fresh_grasp'),('lift','fresh_lift')]
    assert result['completed_skills']==['approach','visual_align','grasp','lift']


def test_resume_rejects_nonconsecutive_history():
    result=run_attempt(start_bundle='x',completed_skills=['grasp'],prepare=None,execute=None,assess=None)
    assert result['status']=='stopped'
