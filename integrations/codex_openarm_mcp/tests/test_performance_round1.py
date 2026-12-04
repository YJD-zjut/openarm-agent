"""Offline output/parameter regression; no hardware/model calls."""
import pytest
from openarm_mcp.server import _result
from openarm_mcp.observation_tools import decision_metadata
from openarm_mcp.errors import AdapterError
from openarm_mcp.skill_preparation import SkillPreparation


def test_single_large_structured_payload_keeps_image_content():
    from mcp import types
    image=types.ImageContent(type='image',mime_type='image/jpeg',data='YWJj')
    body={'status':'succeeded','large':list(range(2000))}
    result=_result(body,extra=[image])
    assert result.structured_content==body and result.content[1]==image
    assert len(result.content[0].text)<200


def test_compact_metadata_keeps_jaw_bounds_timestamps_and_verification():
    body={'camera':{'base_xyz_samples_m':[[1,2,3]]*20,'nominal_envelopes':[{'bounds':[1,2]}],'verified':False,'revision':'r','timestamps':{'received_unix_ns':4}}}
    compact=decision_metadata(body)
    assert 'base_xyz_samples_m' not in compact['camera']
    for key in ('nominal_envelopes','verified','revision','timestamps'):assert compact['camera'][key]==body['camera'][key]


def test_schema_failure_names_missing_field_without_recapture():
    with pytest.raises(AdapterError) as error:SkillPreparation(None).call({'skill':'grasp'})
    assert 'required fields' in error.value.message and 'assessment' in error.value.message
