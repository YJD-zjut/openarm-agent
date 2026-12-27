"""Independent read of Monitor badc027d; pass its research/r07_monitor/B directory."""
import sys,json,io,base64,hashlib,tarfile
from pathlib import Path
import numpy as np
from PIL import Image
from rua_r07b.check_openarm import digest

def files(folder):
    inventory={x.split('\t')[2]:x.split('\t')[0] for x in (folder/'inventory.tsv').read_text().splitlines()[1:]}
    result={}
    for k in ['core','selected']:
        with tarfile.open(folder/(k+'.tar.xz')) as t:
            for m in t:
                if m.isfile():
                    b=t.extractfile(m).read()
                    assert inventory[m.name]==digest(b)
                    result[m.name]=b
    return result


def main(root):
    def data(n):return json.loads((root/f'M01-R07BW{n}/backlog.json').read_bytes())
    a,b=data(2),data(3)
    assert a['prefix_sha256']==b['prefix_sha256'] and a['result']['peak_revision']==b['result']['peak_revision']==11
    assert a['result']['producer_task']==a['late_attachment']!=a['original_task']
    assert b['result']['producer_task'] is None
    d=files(root/'M01-R07BW4')
    stream=list(map(json.loads,d['run/stream.jsonl'].splitlines()))
    assert len({x['reference'] for x in stream})==2 and len({x['time_s'] for x in stream})==1
    for x in stream:
        raw=d['run/stream/'+x['file']]
        assert 'sha256:'+digest(raw)==x['evidence']
        rgb=np.load(io.BytesIO(raw))['rgb']
        assert rgb.ndim==3 and rgb.shape[2]==3
    print('W2 wrong origin, W3 unknown, W4 raw sources',len(stream),len({x['evidence'] for x in stream}))
    summaries=json.loads((root/'I01-R07BE6/samples.json').read_bytes())
    for tag in ('BL3','BL4','BL5R','BL6','BL7','BL10','BL11'):
        d=files(root/('M05-R07'+tag))
        r=summaries[tag]
        request=r['receipt']['used']
        q,res=[json.loads(d[f'job/service/{request}.{part}.json']) for part in ('wire','response')]
        assert q['client_request_id']==res['client_request_id']==request
        assert not q['tools'] and not q['messages'] and not res['grasp_authorized']
        assert q['source']==res['source']
        pic=base64.b64decode(q['image_base64'])
        assert digest(pic)==q['image_sha256']==res['image_sha256']
        stream=list(map(json.loads,d['run/stream.jsonl'].splitlines()))
        record,=[x for x in stream if x['snapshot_id']==q['source']['snapshot_id'] and x['camera']==q['source']['camera']]
        assert record['revision']==r['receipt']['selected_revision']
        raw=d.get('run/stream/'+record['file'])
        if raw:
            assert 'sha256:'+digest(raw)==record['evidence']
            np.testing.assert_array_equal(np.asarray(Image.open(io.BytesIO(pic))),np.load(io.BytesIO(raw))['rgb'])
        prob=np.load(io.BytesIO(base64.b64decode(res['probability_npz_base64'])))['probability']
        assert digest(prob.astype('<f4').tobytes())==res['probability_array_sha256']
        p=np.load(io.BytesIO(d['run/physics.npz']))
        stop=json.loads(d['run/events.json'])['sim_s']
        end=int((p['time']<=stop+1e-9).sum())
        assert end==r['samples_excluding_passive']
        layout=json.loads(d['run/layout.json'])
        obj,ref=layout['block0'],layout['block1']
        idx=np.abs(p['time']-json.loads(d['run/stages.json'])[0]['initial_time']).argmin()
        err=np.linalg.norm(p['qpos'][end-1,obj:obj+2]-p['qpos'][idx,ref:ref+2]+[0,.12])
        links=[set(l for pair in row if 'block0' in pair for l in pair if l!='block0') for row in json.loads(d['run/contacts.json'])[:end]]
        last=max((i for i,x in enumerate(links) if x!={'front_table'}),default=-1)
        only=float(p['time'][end-1]-p['time'][min(last+1,end-1)])
        assert abs(only-r['supported_s'])<1e-8
        print(tag,len(d),'rev',record['revision'],'pixel_match',True if raw else 'unavailable','max',round(float(prob.max()),4),'dist_mm',round(err*1000,3),'table_s',round(only,3),'last',sorted(links[-1]))

if __name__=='__main__':
    assert __debug__
    main(Path(sys.argv[1]))
