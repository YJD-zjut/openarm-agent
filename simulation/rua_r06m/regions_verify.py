"""Read the complete small REGION1 package. No model generation or simulator."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from rua_perception.observation import Identity,Observation
from .probability_regions import ProbabilityRegions


def verify(root):
    for filename in ('outputs.sha256','inputs.sha256'):
        for line in (root/filename).read_text().splitlines():
            checksum,name=line.split(None,1)
            if sha256((root/name).read_bytes()).hexdigest()!=checksum:raise ValueError('hash '+name)
    data=json.loads((root/'outputs/result.json').read_bytes())
    events={r['revision']:r for r in map(json.loads,(root/'inputs/stream.jsonl').read_bytes().splitlines())}
    for row in data['source']:
        revision=row['revision'];event=events[revision];frame=root/'inputs/stream'/event['file']
        if event['evidence']!='sha256:'+sha256(frame.read_bytes()).hexdigest():raise ValueError('capture')
        with np.load(frame,allow_pickle=False) as f:
            body=json.loads(str(f['body']));sid=body['state_id']
            assert event['camera']==row['camera'] and body['time_s']==row['time_s']
            assert int(f['capture_ns'])==event['captured_ns']
            obs=Observation(Identity(sid,sid,event['camera'],body['time_s'],event['frame'],event['source']),
                            f['rgb'],f['z'],f['K'],f['T'],body)
            original=np.asarray(Image.open(root/'outputs'/(str(revision)+'-'+event['camera']+'.png')))
            assert np.array_equal(obs.rgb,original)
        output=root/'outputs'/row['output']
        assert sha256(output.read_bytes()).hexdigest()==row['output_sha256']
        with np.load(output,allow_pickle=False) as saved:
            actual=ProbabilityRegions(obs,saved['probability'],row['query'],row['result']['backend'])
            assert np.array_equal(saved['labels'],actual.labels)
        assert actual.page()==row['result']
        geometries=[]
        for region in row['result']['regions']:
            try:g=actual.geometry(region['region_id'])
            except ValueError as exc:g=dict(error=str(exc))
            geometries.append(dict(region_id=region['region_id'],result=g))
        assert geometries==row['geometry']
    return dict(run=data['run'],professional_outputs=len(data['source']),capture_revisions=sorted({r['revision'] for r in data['source']}),
                status='All original bytes, RGB-D binding, probability labels, region identities and derived geometry match; no new model forward.')


if __name__=='__main__':print(json.dumps(verify(Path(sys.argv[1])),indent=2))
