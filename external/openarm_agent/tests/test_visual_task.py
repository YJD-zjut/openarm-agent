import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import numpy as np
import pytest

from openarm_agent.bridge import SkillRequest
from openarm_agent.local_geometry import LocalGeometry, fit_jacobian, grasp_state
from openarm_agent.mock_gateway import MockGateway
from openarm_agent.schemas import Skill
from openarm_agent.skill_graph import grasp_recovery, visual_choices
from openarm_agent.visual_task import parse_decision, run_visual_task
from tests_support_visual import fixture_snapshot

NOW = datetime.now(timezone.utc)


def geometry(**kwargs):
    result = LocalGeometry(((2., 0.), (0., -3.)), (0.,)*7, NOW+timedelta(hours=1),
                           'synthetic-d435', (500, 200), True, True, 0.)
    return replace(result, **kwargs)


def reply(skill, center=None, visible=True):
    return dict(skill=skill, target_id='red_block', visible=visible,
                center_1000=center, reason='fixture')


def gateway(**kwargs):
    return MockGateway(visual_observe=lambda phase, _: fixture_snapshot(
        'd415' if phase == 'global' else 'd435'), visual_target='red_block', **kwargs)


def move(snapshot, request_id=None):
    return SkillRequest(request_id or uuid4().hex, Skill.MOVE_TO_OBSERVATION_POSE,
                        'red_block', {'pose_id':'e08_right_observation'},
                        {'simulation_only': True}, snapshot.revision)


def test_jacobian_sign_and_limit():
    matrix, residual = fit_jacobian([[1,0], [0,1]], [[2,0], [0,-3]],
                                    heldout=([1,1], [2,-3]))
    assert residual == 0
    delta = geometry(matrix=matrix).delta([480, 180], fixture_snapshot('d435'), NOW,
                                          simulation=True)
    assert delta[0] > 0 > delta[1] and delta[2] == 0
    assert np.linalg.norm(delta) == pytest.approx(.002)


@pytest.mark.parametrize('changes', [{'matrix': ((1,1),(2,2))}, {'verified':False},
                                     {'expires_at':NOW}, {'joints_rad':(.1,)*7}])
def test_geometry_rejects_invalid_calibration(changes):
    with pytest.raises(ValueError):
        geometry(**changes).delta([480,180], fixture_snapshot('d435'), NOW, simulation=True)


def test_wrong_heldout_direction():
    with pytest.raises(ValueError):
        fit_jacobian([[1,0],[0,1]],[[2,0],[0,-3]],heldout=([1,1],[-2,3]))


def test_no_local_before_observation_pose_and_occlusion():
    assert Skill.VISUAL_ALIGN not in visual_choices('global','d435')
    choices = visual_choices('local','d435')
    with pytest.raises(ValueError):
        parse_decision(reply('visual_align', visible=False), choices, 'red_block')
    assert parse_decision(reply('observe_local', visible=False), choices, 'red_block')[0] is Skill.OBSERVE_LOCAL
    with pytest.raises(ValueError):
        parse_decision(reply('visual_align',[1001,500]), choices, 'red_block')


def test_stale_robot_state():
    def stale(phase, timeout):
        snapshot = fixture_snapshot('d415')
        snapshot.robot_state['joint_state']['stamp_ns'] -= 6_000_000_000
        return snapshot
    g = MockGateway(visual_observe=stale, visual_target='red_block')
    s = g.observe(timeout=1)
    assert not g.submit(move(s), timeout=1).success and not g.visual_actions


def test_dedup_after_lost_reply():
    g = gateway(lose_reply_once=True)
    request = move(g.observe(timeout=1))
    with pytest.raises(TimeoutError):
        g.submit(request, timeout=1)
    assert g.submit(request, timeout=1) == g.status(request.request_id, timeout=1)
    assert len(g.visual_actions) == 1
    assert g.submit(replace(request, target_id='other'), timeout=1).error == 'request_id_conflict'


def test_grasp_failure_reobserves():
    failure = grasp_state(contact=True, lifted=True, visual_object_lifted=False)
    assert grasp_recovery(failure) is Skill.OBSERVE_LOCAL
    assert grasp_state(contact=True, lifted=False, visual_object_lifted=None) == 'grasp_candidate'
    assert grasp_state(contact=True, lifted=True, visual_object_lifted=True) == 'grasp_confirmed'


def test_mock_full_loop(tmp_path):
    class Backend:
        answers = iter([reply('move_to_observation_pose'), reply('visual_align',[500,400]), reply('stop')])
        last_call = None

        def complete(self, prompt, **kwargs):
            answer = next(self.answers)
            self.last_call = {'raw_response': json.dumps(answer)}
            return answer, 0

    output = tmp_path/'drill'
    g = gateway()
    result = run_visual_task('抓取桌面上的红色方块并抬升。',g,Backend(),geometry(),output,simulate=True)
    assert result['outcome'] == 'model_stop'
    assert [x['camera_id'] for x in result['cycles']] == ['d415','d435','d435']
    assert len({x['revision'] for x in result['cycles']}) == 3
    assert [x.skill for x in g.visual_actions] == [Skill.MOVE_TO_OBSERVATION_POSE, Skill.VISUAL_ALIGN]
    assert result['hardware_motion_calls'] == 0


def test_historical_xy_stays_diagnostic():
    from pathlib import Path
    folder = Path(__file__).resolve().parents[3]/'results/deepseek_real_stage1'
    sources = ('horizontal_pose6d_x5_reentry_preview','horizontal_pose6d_y5_preview')
    rows = [json.loads((folder/s/'result.json').read_text()) for s in sources]
    matrix, _ = fit_jacobian([r['encoder_fk_delta_mm'][:2] for r in rows],
                             [r['flow_median_px'] for r in rows])
    assert matrix[0,0] < 0 < matrix[0,1]
    with pytest.raises(ValueError):
        geometry(matrix=matrix,verified=False).delta([480,180], fixture_snapshot('d435'), NOW, simulation=True)
