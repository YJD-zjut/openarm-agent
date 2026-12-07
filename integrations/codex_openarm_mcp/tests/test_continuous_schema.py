from openarm_mcp.skill_execution import continuous_schema


def test_continuous_schema_is_bounded_to_existing_skills():
    schema = continuous_schema()
    assert schema['properties']['steps']['maxItems'] == 4
    assert 'lift' in schema['properties']['steps']['items']['properties']['skill']['enum']


def test_invalid_later_step_cannot_execute_earlier_step(monkeypatch):
    import pytest
    from openarm_mcp.errors import AdapterError
    from openarm_mcp.skill_execution import SkillExecution
    def forbidden(*args, **kwargs):
        raise AssertionError('validation must finish before execution')
    monkeypatch.setattr('openarm_mcp.skill_execution.subprocess.run', forbidden)
    with pytest.raises(AdapterError):
        SkillExecution(armed=True).call_continuous({'steps':[
            {'skill':'approach','bundle_id':'a'},
            {'skill':'lift','bundle_id':'b'}]})
