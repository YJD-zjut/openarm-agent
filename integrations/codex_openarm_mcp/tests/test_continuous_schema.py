from openarm_mcp.skill_execution import continuous_schema


def test_continuous_schema_is_bounded_to_existing_skills():
    schema = continuous_schema()
    assert schema['properties']['steps']['maxItems'] == 4
    assert 'lift' in schema['properties']['steps']['items']['properties']['skill']['enum']
