"""Fault injection on actual commissioned geometry; never starts ROS."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from scene.protected import verify, load_protected, ROOT


class Fake:
    def __init__(self):
        self.scene = dict(is_diff=False,robot_model_name='openarm',
                          world=dict(collision_objects=[]),robot_state=dict(attached_collision_objects=[]),
                          allowed_collision_matrix=dict(entry_names=['openarm_right_hand'],
                                                        entry_values=[dict(enabled=[False])]))
        self.calls = []
        self.objects = load_protected()
        self.reads = 0

    def read(self, *, planning_context):
        assert planning_context
        self.reads += 1
        return deepcopy(self.scene)

    def apply(self,diff):
        self.calls.append(deepcopy(diff))
        assert set(diff)=={'world','robot_state','is_diff'}
        assert diff['is_diff'] and diff['robot_state']['is_diff']
        self.scene['world']['collision_objects'].extend(diff['world']['collision_objects'])
        self.scene['robot_state']['attached_collision_objects'].extend(diff['robot_state']['attached_collision_objects'])
        return True


def test_check_restore_and_repeat(tmp_path):
    b=Fake()
    unrelated=deepcopy(b.objects['front_table']['value'])
    unrelated['id']='other'
    b.scene['world']['collision_objects'].append(unrelated)
    assert verify(b,tmp_path)['status']=='missing' and not b.calls
    first=verify(b,tmp_path,restore=True)
    assert first['status']=='restored' and first['acknowledged']
    assert b.scene['world']['collision_objects'][0]==unrelated
    for name in ('before','intent','after','result'):
        assert (Path(first['directory'])/(name+'.json')).is_file()
    assert verify(b,tmp_path,restore=True)['status']=='verified'
    assert len(b.calls)==1


@pytest.mark.parametrize('present',['world','attached'])
def test_partial(tmp_path,present):
    b=Fake()
    if present=='world':
        b.scene['world']['collision_objects']=[b.objects['front_table']['value']]
    else:
        b.scene['robot_state']['attached_collision_objects']=[b.objects['right_d435_bracket_envelope']['value']]
    assert verify(b,tmp_path,restore=True)['status']=='restored'
    assert len(b.calls[0]['world']['collision_objects'])==int(present=='attached')
    assert len(b.calls[0]['robot_state']['attached_collision_objects'])==int(present=='world')


@pytest.mark.parametrize('fault',['duplicate','wrong_location','geometry','payload','acm','model','busy','pending','drift'])
def test_preflight_blocks(tmp_path,fault):
    b=Fake()
    world=b.scene['world']['collision_objects']
    attached=b.scene['robot_state']['attached_collision_objects']
    table=b.objects['front_table']['value']
    bracket=b.objects['right_d435_bracket_envelope']['value']
    if fault=='duplicate':
        world.extend([table,table])
    elif fault=='wrong_location':
        world.append(bracket['object'])
    elif fault=='geometry':
        bracket['touch_links']=[]
        attached.append(bracket)
    elif fault=='payload':
        bracket['object']['id']='carried'
        attached.append(bracket)
    elif fault=='acm':
        b.scene['allowed_collision_matrix']={}
    elif fault=='model':
        b.scene['robot_model_name']='wrong'
    elif fault=='drift':
        read=b.read
        def changed(**kwargs):
            if b.reads:world.append(table)
            return read(**kwargs)
        b.read=changed
    else:
        (tmp_path/'attempts').mkdir()
        lock=tmp_path/'attempts'/('active.json' if fault=='busy' else 'scene_maintenance.json')
        lock.write_text('{}')
    assert verify(b,tmp_path,restore=True)['status']=='blocked'
    assert not b.calls
    if fault in ('pending','busy'):assert lock.read_text()=='{}'


@pytest.mark.parametrize('fault',['timeout','partial','rejection','acm_change','other_removed'])
def test_uncertain_write_never_replayed(tmp_path,fault):
    b=Fake()
    other=deepcopy(b.objects['front_table']['value'])
    other['id']='other'
    b.scene['world']['collision_objects'].append(other)
    apply=b.apply
    def fail(diff):
        apply(diff)
        if fault=='timeout':raise TimeoutError('unknown')
        if fault=='partial':b.scene['world']['collision_objects'].pop()
        if fault=='other_removed':b.scene['world']['collision_objects'].pop(0)
        if fault=='acm_change':b.scene['allowed_collision_matrix']['entry_values'][0]['enabled']=[True]
        return fault!='rejection'
    b.apply=fail
    result=verify(b,tmp_path,restore=True)
    assert result['status']=='reconcile_required' and result['maintenance_pending']
    assert verify(b,tmp_path)['maintenance_pending']
    assert verify(b,tmp_path,restore=True)['status']=='blocked'
    assert len(b.calls)==1


def test_configuration_pin(tmp_path):
    config=tmp_path/'config/scene/measured_20261130.json'
    config.parent.mkdir(parents=True)
    config.write_text('{}')
    with pytest.raises(ValueError,match='unapproved'):
        load_protected(tmp_path)
