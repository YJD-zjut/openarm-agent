"""Controlled physical mediator, not a policy. Reuse the B body and consumer.

No downstream task, CLIPSeg query or region is passed into the subscription.
Only after the handoff may the controller-side test ask about an earlier place.
"""
import argparse
import json
from time import monotonic_ns

from rua_r06m.clip_local_service import Resident
from rua_r07bm.transfer import Body, Scene, Fixture, OUT, TASKS, dominant
from study import run
from .focus import FocusHistory


class Background(Body):
    """Optical nuisance on the existing support only. No geometry/force edits."""
    def _integrate(self):
        active = getattr(self, 'background', False) and .75 - 1e-9 <= self.d.time < 1.45 - 1e-9
        if active != getattr(self, 'wash', False):
            self.wash = active
            rgba = self.m.geom('front_table').rgba
            before = rgba.copy()
            if active:
                self.original = before
                rgba[:3] = [.20, .57, .78]
            else:
                rgba[:] = self.original
            with (self.run/'background.jsonl').open('a') as file:
                print(json.dumps(dict(t=self.d.time, before=before.tolist(), after=rgba.tolist())), file=file)
        super()._integrate()


class TestScene(FocusHistory, Scene):
    sim_class = Background

    def __init__(self, *, background, **kwargs):
        self.background = background
        super().__init__(**kwargs)

    def started(self, sim):
        super().started(sim)
        sim.background = self.background
        p = OUT/'intervention.json'
        spec = json.loads(p.read_bytes())
        spec.update(support_flash_s=[.75,1.45] if sim.background else None)
        p.write_text(json.dumps(spec))

    def call(self, sim, name, args, events):
        start, sim_t = monotonic_ns(), sim.d.time
        result = super().call(sim, name, args, events)
        done = monotonic_ns()
        with (OUT/'bounds.jsonl').open('a') as f:
            print(json.dumps(dict(tool=name, start=start, end=done, before=sim_t, after=sim.d.time)), file=f)
        return result


class TestOnly(Fixture):
    """Identical developer test in all arms except query scope and computation timing."""
    def configure(self, name, args, result):
        if name == 'index_motion_history':
            del args['description']
            args['prepare_spatial'] = self.mode == 'prepared'
        if name == 'read_motion_index':
            args['description'] = 'red block'
            if self.mode in ('local', 'prepared'):
                # Use only an already-received surface in the initial D415
                # snapshot. Fixed eye and same initial simulation time. This
                # test predicate is NOT in the reader or a model prompt.
                seen = [s for s in result(2)['surfaces']['d415'] if dominant(s['rgb'], 1)]
                if len(seen) != 1:
                    return None, {}
                x, y = (round(u) for u in seen[0]['uv'])
                r = result(0)['initial']['history']['d415']['first_revision']
                args['focus'] = dict(revision=r, x=x, y=y)
        return name, args


def main():
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=('latest','global','local','prepared'))
    p.add_argument('layout', choices=('west','east'))
    p.add_argument('condition', choices=('pulse','constant','other','stays'))
    p.add_argument('--flash', action='store_true')
    p.add_argument('--port', required=True, type=int)
    a = p.parse_args()
    with Resident(OUT/'service', OUT.name, 'cuda', port=a.port) as client:
        scene = TestScene(task=TASKS[0], semantic_port=19152, professional=client.predict,
                          condition=a.condition, layout=a.layout, background=a.flash)
        try:
            root = run(OUT.name, model=TestOnly(a.mode), experiment=scene, effort='low',
                       limit=None, followup_tasks=TASKS[1:])
        finally:
            scene.close_indices()
    ev = json.loads((root/'events.json').read_bytes())
    print('end', ev['termination'], ev['sim_s'], 'forwards', len(client.records))
    for row in ev['calls']:
        r = row['result']
        print(row['i'], row['tool'], row['schema'], r.get('status'), r.get('error'),
              r.get('peak_revision'), r.get('selected_revision'), r.get('projection'))
    assert ev['termination'] == 'stop'


if __name__ == '__main__':
    main()
