"""Registered developer-directed physical mediation test. Never a robot policy.

The disposable fixture transport is the only part that knows the two goals.
The professional model sees only a chosen frame and a text query. The fixture
receives no object ID, layout, intervention flag/time, world truth or evaluator.
"""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
from time import monotonic_ns

from rua_r04b.visibility import ViewBody
from rua_r06m.clip_local_service import Resident
from rua_r06m.continuation import Pair
from study import run
from .reader import MotionHistory

OUT = Path(os.environ['R04_OUTPUT'])
TASKS = ('Developer fixture. Lift the blue block and hold it. Record the chest view.',
         'If the initially green marker was seen red, place the blue block 12 cm in base '
         'negative Y from the marker when red, release and withdraw. With insufficient '
         'evidence leave the load held, outcome unresolved.')


class Body(ViewBody):
    # The R04 optical intervention is independent of the control and scoring.
    def _integrate(self):
        if getattr(self, 'stays', False) and self.d.time >= 4.-1e-9:
            self.event_active = False  # no return edge in this positive control
        super()._integrate()


class Scene(MotionHistory, Pair):
    sim_class = Body

    def __init__(self, *, condition, layout, **kwargs):
        self.optical_case, self.layout = condition, layout
        super().__init__(**kwargs)

    def setup(self):
        cfg, api, goal, budget = super().setup()
        u, v, yaw = {'west':(-.115,.020,-.1), 'east':(-.078,.042,.19)}[self.layout]
        cfg['objects'][1] = [u,v,yaw,'green']
        cfg['case'] = 'R07B-' + self.layout
        from rua_r05m.session_binding import fingerprint
        self.digest = fingerprint(cfg)
        return cfg, api, goal, budget

    def begin(self, sim, hist, events):
        messages = super().begin(sim, hist, events)
        # The inherited registration is a generic native profile. Disambiguate
        # this fixture before the first request, including its actual backend.
        path = sim.run/'registration.json'
        record = json.loads(path.read_bytes())
        record.update(model='developer fixture + local CLIPSeg, no VLM',budget='no generative tokens')
        path.write_text(json.dumps(record, indent=2))
        return messages

    def started(self, sim):
        sim.optical_geom = 'block0' if self.optical_case == 'other' else 'block1'
        sim.optical_change = self.optical_case != 'constant'
        sim.stays = self.optical_case == 'stays'
        (OUT/'run').write_text(sim.run.name)
        (OUT/'intervention.json').write_text(json.dumps(dict(
            case=self.optical_case, layout=self.layout, geom=sim.optical_geom, config=self.digest,
            interval_s=[1.5, None if sim.stays else 4.], material_only=True)))


def dominant(rgb, i):
    return rgb[i] > max(v for j, v in enumerate(rgb) if j != i)


def referent(read):
    """Simple task-specific *test* interpretation. No fallback target or point."""
    if read.get('status') != 'read' or read.get('comparison', {}).get('status') != 'fixed_rays':
        return None
    chosen = []
    for r, v in zip(read['review']['regions'], read['comparison']['regions'], strict=True):
        if (r['label'] == v['label'] and r['visible_median_m'] and v['before']
                and dominant(v['before']['rgb'], 1) and dominant(r['median_rgb'], 0)):
            chosen.append(r['visible_median_m'])
    return chosen[0] if len(chosen) == 1 else None


class Fixture:
    def __init__(self, mode):
        self.n = 0
        self.mode = mode

    def configure(self, name, args, result):
        return name, args

    def __call__(self, data):
        i = self.n
        self.n += 1
        messages = data['messages']
        def result(j):
            m, = [m for m in messages if m.get('tool_call_id') == f'developer-{j}']
            return json.loads(m['content'])
        goals = tuple(m['content'] for m in messages if m['role']=='user' and isinstance(m['content'],str))
        selected = None
        name, args = None, {}
        if i == 0 and goals == TASKS[:1]:
            name, args = 'watch_camera', dict(views=['d415'])
        elif i == 1 and 'reference' in result(0):
            name, args = 'index_motion_history', dict(reference=result(0)['reference'],camera='d415',
                selection='latest' if self.mode == 'latest' else 'change',
                description='red block', prefetch=self.mode in ('prefetch','deferred'))
            if self.mode == 'deferred':
                args['after_sample'] = True
        elif i == 2 and 'index_id' in result(1):
            name = 'get_robot_snapshot'
        elif i == 3 and 'snapshot_id' in result(2):
            hits = [j for j,r in enumerate(result(2)['surfaces']['d415']) if dominant(r['rgb'],2)]
            if len(hits)==1:
                name, args = 'prepare_grasp_preview', dict(snapshot_id=result(2)['snapshot_id'],
                                                          view='d415',index=hits[0])
        elif i == 4 and result(3).get('options'):
            name, args = 'execute_grasp_attempt', dict(preview_id=result(3)['options'][0]['preview_id'],
                                                       after_operation=result(2)['operation_number'])
        elif i == 6 and goals == TASKS and result(4).get('status') == 'completed':
            name, args = 'read_motion_index', dict(index_id=result(1)['index_id'])
        elif i == 7 and referent(result(6)) is not None:
            name = 'get_robot_snapshot'
        elif i == 8 and 'snapshot_id' in result(7):
            selected = referent(result(6))
            if selected is not None:
                name, args = 'place_on_support', dict(snapshot_id=result(7)['snapshot_id'],
                    after_operation=result(7)['operation_number'],x_m=selected[0],y_m=selected[1]-.12)
        elif i == 9 and result(8).get('status')=='completed':
            name = 'get_robot_snapshot'
        elif i == 10:
            name, args = 'stop_watch', dict(reference=result(0)['reference'])
        name, args = self.configure(name, args, result)
        with (OUT/'decisions.jsonl').open('a') as f:
            print(json.dumps(dict(turn=i,ns=monotonic_ns(),mode=self.mode,tool=name,
                                   args=args,observed_point=selected)), file=f)
        msg = dict(role='assistant', content='Test fixture boundary. No policy or success claim.')
        if name and name in {t['function']['name'] for t in data['tools']}:
            msg.update(content='',tool_calls=[dict(type='function',id=f'developer-{i}',
                       function=dict(name=name,arguments=json.dumps(args)))])
        return dict(profile='openarm-g-native',synthetic='developer fixture only',
                    capacity=4096,usage=dict(prompt_tokens=5,completion_tokens=2,total_tokens=7),
                    choices=[dict(finish_reason='tool_calls' if msg.get('tool_calls') else 'stop',message=msg)])


def main():
    p = ArgumentParser()
    p.add_argument('mode', choices=('latest','change','prefetch','deferred'))
    p.add_argument('layout', choices=('west','east'))
    p.add_argument('condition', choices=('pulse','constant','other','stays'))
    p.add_argument('--port', type=int, default=19308)
    a = p.parse_args()
    with Resident(OUT/'service', OUT.name, 'cuda', port=a.port) as client:
        scene = Scene(task=TASKS[0], semantic_port=19152, professional=client.predict,
                      condition=a.condition, layout=a.layout)
        try:
            root = run(OUT.name,model=Fixture(a.mode),experiment=scene,effort='low',
                       limit=None,followup_tasks=TASKS[1:])
        finally:
            scene.close_indices()
    events = json.loads((root/'events.json').read_bytes())
    print('end',events['termination'],events['sim_s'],'forwards',len(client.records),flush=True)
    print([(x['i'], x['tool'], x['result'].get('status'), x['result'].get('error'))
           for x in events['calls']], flush=True)
    assert events['termination'] == 'stop'


if __name__ == '__main__':
    main()
