"""Pure input-contract controls on copied timestamps, never actual new exposures."""
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sys
import numpy as np


def main(module_path,inputs,expect):
    out=Path(os.environ['R04_OUTPUT'])
    spec=importlib.util.spec_from_file_location('fixed_openarm_feed',module_path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    first,second=list(map(json.loads,(inputs/'stream.jsonl').read_bytes().splitlines()))[:2]
    assert first['state_id']==second['state_id'] and first['camera']!=second['camera']
    cases=[]
    for kind in ('legacy','overlap','shared_state_capture','bad_publication_order'):
        e1,e2=deepcopy(first),deepcopy(second)
        root=out/kind/e1['run'];(root/'stream').mkdir(parents=True)
        for e in (e1,e2):(root/'stream'/e['file']).symlink_to((inputs/'stream'/e['file']).resolve())
        if kind in ('overlap','bad_publication_order'):
            e1['received_ns']=e2['captured_ns']+1
            e1['sensor_ready_ns']=e1['received_ns']+1
            e1['published_ns']=e1['received_ns']+2
            assert e1['published_ns']<e2['received_ns']
        if kind=='shared_state_capture':
            file=root/'stream'/e2['file']
            with np.load(file,allow_pickle=False) as z:packet={k:z[k].copy() for k in z.files}
            file.unlink()  # this link is a just-created fixture, original remains untouched
            packet['capture_ns']=np.array(e1['captured_ns'])
            np.savez_compressed(file,**packet)
            e2['captured_ns']=e1['captured_ns']
            e2['evidence']='sha256:'+sha256(file.read_bytes()).hexdigest()
        if kind=='bad_publication_order':
            e2.update(received_ns=e2['captured_ns'],sensor_ready_ns=e2['captured_ns']+1,published_ns=e2['captured_ns']+2)
        (root/'events.json').write_text(json.dumps(dict(kind=kind,fixture=True,events=[e1,e2]),indent=2))
        feed=module.OpenArmFeed(root,e1['reference'],['d415','d435'],lambda *a,**kw:None)
        error=None;packet=None;digests={}
        try:
            feed.add(e1);feed.add(e2)
            feed.finish_publications()
            chosen=feed.box.take();packet=chosen['source']
            assert set(packet['views'])=={'d415','d435'} and not packet['absent']
            for camera in packet['views']:
                obs=feed.observation(packet,camera)
                original=e1 if camera==e1['camera'] else e2
                with np.load(inputs/'stream'/original['file'],allow_pickle=False) as z:
                    assert np.array_equal(z['rgb'],obs.rgb)
                    assert np.array_equal(z['z'],obs.view.depth,equal_nan=True)
                    assert np.array_equal(z['K'],obs.K) and np.array_equal(z['T'],obs.view.source['T_base_camera'])
                digests[camera]=sha256(obs.rgb.tobytes()).hexdigest()
        except ValueError as exc:error=str(exc)
        accepted=error is None
        target=kind=='legacy' or expect=='fixed' and kind in ('overlap','shared_state_capture')
        assert accepted==target,(kind,accepted,error)
        if not accepted:assert error=='late source'
        cases.append(dict(kind=kind,fixture=True,accepted=accepted,error=error,rgb_sha256=digests,source=packet))
    (out/'result.json').write_text(json.dumps(dict(expected=expect,cases=cases,
        source_sha256=sha256(module_path.read_bytes()).hexdigest(),
        scope='Synthetic publication timestamps or common-state capture stamp in copies. RGB-D/poses unchanged. No inference/physical step/hardware or automatic permission claim.'),indent=2,allow_nan=False))
    print(expect,[(r['kind'],r['accepted']) for r in cases],flush=True)


if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
