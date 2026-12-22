"""Offline evaluation of the exact registered development initial condition."""
import json
import sys
from pathlib import Path

from evaluate import evaluate
from rua_r05m.new_task import NewTask, FIXTURES


def score(path):
    path = Path(path)
    load = lambda name: json.loads((path / (name + '.json')).read_text())
    config = load('config')
    key, goal = config['case'].split('-')
    if goal != 'hold':
        raise ValueError('unregistered goal')
    expected, _, _, _ = NewTask(key).setup()
    if config != expected:
        raise ValueError('full registered configuration mismatch, including q0')
    report = evaluate(path)
    target_id = 'block' + str(FIXTURES[key][1])
    by_id = {obj['block']: obj for obj in report['objects']}
    assert set(by_id) == {'block0', 'block1'}
    for index, item in enumerate(config['objects']):
        assert by_id['block' + str(index)]['color'] == item[3]
    events = load('events')
    result = dict(
        run=path.name, full_registered_config_matches=True,
        target=by_id[target_id],
        others=[obj for identity, obj in by_id.items() if identity != target_id],
        termination=events['termination'], decision_sim_s=events['sim_s'],
        last_recorded_sim_s=report['seconds'],
        legacy_grade='not invoked: this initial-pose variant has its own complete registered configuration',
        physical_metric_source='unchanged evaluate.py, archived qpos and sampled contacts',
        safety=None, long_term_retention=None, training_label=None,
    )
    return result


if __name__ == '__main__':
    print(json.dumps(score(sys.argv[1]), indent=2))
