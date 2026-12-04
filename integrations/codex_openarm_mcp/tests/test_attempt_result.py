from openarm_mcp.attempt_result import classify


def test_success_does_not_claim_object_success_without_evidence():
    out = classify({'status': 'succeeded', 'skill': 'lift'})
    assert out['status'] == 'needs_agent_decision'
    assert out['completed_skills'] == ['lift']


def test_failed_skill_requests_agent_recovery():
    out = classify({'status': 'failed', 'skill': 'approach', 'error': 'no_feasible_candidate'},
                   completed_skills=['observation'])
    assert out['status'] == 'needs_agent_decision'
    assert out['failed_skill'] == 'approach'
    assert out['failure_type'] == 'no_feasible_candidate'


def test_unknown_execution_stops_without_retry():
    out = classify({'status': 'unknown', 'skill': 'grasp'})
    assert out['status'] == 'stopped'
    assert out['failure_type'] == 'execution_state_unknown'
