"""Read only S014 and D006 portable evidence; no authority over execution."""
from hashlib import sha256
import json
import math
from pathlib import Path
import tarfile
from rua_r06.reconcile import check
from rua_r06.review_release_edges import inspect
from rua_r06.quarantine import audit_tail
from rua_r05.exchanges import panda
from rua_r05.placement_windows import placement


def load(folder):
    refs = dict(line.split('  ', 1)[::-1] for line in (folder/'originals.sha256').read_text().splitlines())
    archive = folder/'subset.tar.xz'
    check(sha256(archive.read_bytes()).hexdigest() == (folder/'subset.sha256').read_text().split()[0], 'archive')
    with tarfile.open(archive) as t:
        content = {}
        for m in t:
            check(m.isfile() and m.name not in content, 'duplicate or unsupported member')
            raw = t.extractfile(m).read()
            check(sha256(raw).hexdigest() == refs[m.name], 'digest')
            content[m.name] = raw
    root, = [n.split('/')[0] for n in content if n.endswith('/control/audit.jsonl')]
    ledger, = [n for n in content if n.startswith(root+'/') and n.endswith('.jsonl') and len(Path(n).stem)==32]
    def lines(n):
        return list(map(json.loads, content[n].splitlines()))
    return lines(ledger), lines(root+'/control/audit.jsonl'), lines(root+'/evaluation/a11.jsonl')


def compare(original, alternative, *, body=19, prefix=5):
    e, ops, a = original
    f, other, b = alternative
    tail = audit_tail(e, ops)
    panda(f, other)
    check(not f[-1]['unknown'] and not f[-1]['locked'], 'alternative not confirmed')
    check(tail['prefix_count']==prefix and len(ops)==prefix+2 and len(other)==prefix+3, 'operation lineage')
    check([o['cmd'] for o in ops[:-1]] == [o['cmd'] for o in other[:-2]], 'prefix')
    check(ops[-1]['cmd']['release_continuity']=='hand_or_table' and
          dict(ops[-1]['cmd'],release_continuity='supported_open')==other[-2]['cmd'], 'control contrast')
    fields = ['time','objects','fingers','pairs','tcp','basis','pads','action']
    check(0<len(a)<len(b) and all(x[k]==y[k] for x,y in zip(a,b) for k in fields), 'observed physical overlap')
    check(all(x['ctrl']==y['ctrl'] for x,y in zip(a[:-1],b)), 'control mismatch')
    # Original endpoint is a terminal observation; the other arm continues.
    check(a[-1]['terminal'] and not b[len(a)-1]['terminal'], 'stop boundary')
    release = [x for x in b if x['key'][0]==other[-2]['receipt']['execution']]
    check({b for x in release for _,b,_ in x['fingers']}=={body},'release body')
    check(release[-1]['terminal'], 'incomplete')
    settled = b[b.index(release[-1]):]
    check(all(1 in x['objects'][str(body)]['links'] and not x['fingers'] for x in settled), 'withdrawal window')
    def pos(x):
        return x['objects'][str(body)]['xyz']
    start = next(i for i,x in enumerate(b) if x['terminal'])
    stop = next(i for i,x in enumerate(b) if x['action']=='release')
    return dict(shared_samples=len(a),equal_fields=fields,matched_control_samples=len(a)-1,
                original_prefix=placement(a[start:stop],body),alternative=placement(b[start:],body),
                unsupported_worker_samples=[x['index'] for x in a if x['error']=='release support lost'],
                table_no_fingers_after_open_s=settled[-1]['time']-settled[0]['time'],
                max_object_drift_m=max(math.dist(pos(x),pos(settled[0])) for x in settled),
                withdrawal_m=math.dist(settled[-1]['tcp'],settled[0]['tcp']),
                scope='Physical samples only. Unknown original tail stays unknown. No inferred permission or training label.')


if __name__=='__main__':
    s,d=[Path('rua_r06/results')/name for name in ('R06S014','R06D006')]
    out=compare(load(s),load(d))
    out['edge']=[inspect(p) for p in (s,d)]
    print(json.dumps(out,indent=2,allow_nan=False))
