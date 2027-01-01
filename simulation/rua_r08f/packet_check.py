"""F238 measure lossless archival on all original OF234 camera packets."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from types import SimpleNamespace as NS
import zlib

import numpy as np
from rua_r04.history import frame
from .gap_audit import records
from .packet import save,depth


def trial():
    assert __debug__
    h,p,get=records('234')
    packets=list(map(json.loads,get('stream.jsonl').splitlines()))
    times={'standard':[],'filtered':[],'restore':[]}
    sizes=Counter()
    references={}
    cameras=Counter()
    dig=sha256()
    with TemporaryDirectory() as tmp:
        proxy=NS(run=p,stream_dir=Path(tmp),subscriptions=references)
        for i,row in enumerate(packets):
            name=row['file']
            ref=row['reference']
            old=get('stream/'+name)
            assert row['evidence']=='sha256:'+sha256(old).hexdigest()
            sizes['original']+=len(old)
            with np.load(BytesIO(old),allow_pickle=False) as a:
                fields=dict(a)
            variants=[('standard',np.savez_compressed),('filtered',save)]
            for k,method in (variants if i%2 else reversed(variants)):
                buf=BytesIO()
                t=perf_counter_ns()
                method(buf,**fields)
                raw=buf.getvalue()
                times[k].append((perf_counter_ns()-t)*1e-6)
                sizes[k]+=len(raw)
                if k=='standard':
                    assert raw==old
                else:
                    fresh=raw
            t=perf_counter_ns()
            with np.load(BytesIO(fresh),allow_pickle=False) as a:
                values={k:(depth(a) if k=='z' else a[k]) for k in fields}
            times['restore'].append((perf_counter_ns()-t)*1e-6)
            for k,v in fields.items():
                dst=values[k]
                assert dst.dtype==v.dtype and dst.shape==v.shape and dst.tobytes()==v.tobytes()
            dig.update(sha256(fresh).digest())
            file=proxy.stream_dir/name
            with file.open('xb') as f:f.write(fresh)
            entry=dict(row,evidence='sha256:'+sha256(fresh).hexdigest())
            references.setdefault(ref,NS(log=[])).log.append(entry)
            event,obs=frame(proxy,ref,entry['revision'])
            assert event==entry and obs.identity.state_id==row['state_id']
            assert np.array_equal(obs.view.depth,fields['z']) and np.array_equal(obs.rgb,fields['rgb'])
            cameras[obs.identity.camera]+=1
            file.unlink()  # transient copy, sealed source is never written
    return dict(original=h['job'],source=p.name,cameras=cameras,
            numpy=np.__version__,zlib=zlib.ZLIB_RUNTIME_VERSION,bytes=sizes,
            encoded_ratio=sizes['filtered']/sizes['original'],filtered_hash_chain=dig.hexdigest(),
            time_ms={k:dict(sum=sum(v),median=median(v)) for k,v in times.items()},
            all_fields_bitwise_equal=True,all_pass_history=True,
            scope='Alternating in-memory encode, complete filtered read. No service or motion. No disk time.')


if __name__=='__main__':
    print(json.dumps(trial(),allow_nan=False,indent=1))
