"""Monitor, offline only. Run via job.sh ID close <snapshot>. No worker, model or physics."""
import copy,gzip,hashlib,itertools,json,math,re,traceback
from pathlib import Path
from collections import Counter
if not __debug__:raise RuntimeError
D=Path('r03c_data')
def src(i):return D/f'G2S{i:02}'
def sha(b):return hashlib.sha256(b).hexdigest()
def lines(p):return list(map(json.loads,p.read_bytes().splitlines()))
def trace(d):return (d/'evaluation/trace.jsonl').read_bytes().splitlines()
def gz(d):return list(map(json.loads,gzip.open(d)))
def q(x):return round(x,6)
def stats():
    book=json.loads((D/'G2-resources.json').read_bytes())['complete_archives']
    assert len({a['tag'] for a in book})==len(book)
    totals=[0]*4;finish=Counter()
    for a in sorted(book,key=lambda a:a['tag']):
        d=D/a['tag']; f=json.loads((d/'files.json').read_bytes())
        rs=list(d.glob('*.response'))
        finish.update(json.loads(p.read_bytes())['choices'][0]['finish_reason'] for p in rs)
        row=[len(trace(d)),len(rs),sum(json.loads(p.read_bytes())['usage']['total_tokens'] for p in rs),sum(k.endswith('.wire') for k in f)]
        assert row[:3]==[a[k] for k in ('steps','requests','tokens')],(d,row,a)
        totals=[x+y for x,y in zip(totals,row)]
        if row[-1]:print(d.name,'steps responses tokens wires',row)
    print('finish reasons',finish)
    print('resource rows',len(book),'totals',totals,'missing',sorted(set(map(src,range(1,45)))-{D/a['tag'] for a in book}))
def files(d):
    f=json.loads((d/'files.json').read_bytes());absent=[];w={}
    for k,h in f.items():
        p=d/k
        if p.is_file():b=p.read_bytes()
        elif k.endswith('.wire'):
            b=re.sub(rb'@R02PNG([0-9a-f]{64})@',lambda m:(D/(m[1].decode()+'.b64')).read_bytes(),(d/(k+'.refs')).read_bytes())
            w[int(p.stem)]=json.loads(b)
        elif (d/(p.name+'.gz')).exists():b=gzip.decompress((d/(p.name+'.gz')).read_bytes())
        else:absent.append(k);continue
        assert sha(b)==h,k
    print(d.name,'hashed',len(f)-len(absent),'absent',','.join(absent))
    assert all(k.endswith(('.xml','.npz')) for k in absent)
    return f,w
# Includes Scientist 27eae2c batch normalization cross-check. Keep raw calls separate.
def wire(d,f,w,group):
    assert len(w)==len(group('preflight'))==len(group('delivery'))==len(group('charge'))
    calls={};normalized={};tokens=0
    for j in range(1,len(w)+1):
        p=group('preflight')[j-1]; r=json.loads((d/f'{j}.response').read_bytes())
        assert p['wire']==group('delivery')[j-1]['wire']==f[f'{j}.wire'] and p['spent']==tokens
        assert not any(s in json.dumps(w[j]['messages']) for s in ['solve_z_N','balance_N','evaluation/trace','peak_opposed_air_m'])
        tokens+=r['usage']['total_tokens'];assert tokens==group('charge')[j-1]['spent']
        from r03c import protocol
        if r['choices'][0]['finish_reason']=='tool_calls':
            normalized.update({cid:(name,args) for cid,name,args in protocol(r['choices'][0],None,spatial=True)})
        m=r['choices'][0]['message']
        for c in m.get('tool_calls',[]):
            fn=c['function'];assert c['id'] not in calls and fn['name'] in {t['function']['name'] for t in w[j]['tools']}
            calls[c['id']]=(fn['name'],json.loads(fn['arguments']))
    intents={e['cid']:(e['tool'],e['args']) for e in group('g2_intent') if not e['parent']}
    print('model',len(w),tokens,'calls',len(calls),'unmatched',set(calls)^set(intents),'tools',[n for n,_ in calls.values()])
    decisions={x['id']:x['intent'].get('call_id') for x in group('decision')}
    authorized={decisions[x['decision']] for x in group('authorized')}
    rejected=[]
    for k in calls.keys()&intents.keys():
        if calls[k]==intents[k]:continue
        # Original model intention and parser rejection are different evidence.
        assert intents[k][0]=='invalid_batch' and normalized[k]==intents[k],k
        assert k not in authorized,k
        rejected.append(k)
    print('raw calls preserved; parser rejected without authorization',sorted(rejected))
    assert calls.keys()==intents.keys()
def negatives(a):
    from r03g2_carriage import transferable
    assert transferable(a)
    for name,mut in [('replace',lambda v:v['samples'][3][3][0].__setitem__(1,21)),('lost',lambda v:v['samples'][3].__setitem__(3,[])),('drop',lambda v:v['samples'].pop()),('swap',lambda v:v['samples'].reverse()),('nan',lambda v:v['samples'][3].__setitem__(2,float('nan'))),('unknown',lambda v:v['receipt'].update(status='unknown')),('stale',lambda v:v['state46'].update(time=0)),('wrong',lambda v:v['state46']['carriage'].update(body=777))]:
        v=copy.deepcopy(a);mut(v);print('transferable',name,bool(transferable(v)));assert not transferable(v)
def release(a,xs,loads):
    from r03d_support import tabletop
    start=a['start']*25; end=a['end']*25
    z=xs[:-1];o=lambda x:x['objects']['19']
    def table(x):return any(p[:4]==[6,p[1],1,19] and p[6][2]>.9 and p[7]>=0 for p in x['pairs'])
    def N(l,r):return sum(t['force_N'][2] for t in l['contacts'] if t['role']==r)
    missing=[i for i,x in enumerate(z) if 1 not in o(x)['links']]
    runs=[len(list(g)) for ok,g in itertools.groupby(z,lambda x:1 not in o(x)['links']) if ok]
    before=loads[start-25:start]; ls=loads[start:end]
    if missing:
        j=missing[0];l=ls[j];print('loss',l['solve_s'],q(o(z[j])['clearance']*1000),q(N(l,'table')),q(N(l,'hand')),q(l['pre_vz']*1000),len(z[j]['fingers']))
    print('open',a['start'],a['cmd'],'W,last,pre25max,openPeak,endHand',*[q(v) for v in (ls[0]['weight_N'],N(before[-1],'table'),max(N(l,'table') for l in before),max(N(l,'table') for l in ls),N(ls[-1],'hand'))],
          'tableOnlyStartEnd',[(table(x),o(x)['links'],len(x['fingers'])) for x in (z[0],xs[-1])],
          'missing count/max/first(0)/noPad',len(missing),max(runs or [0]),missing[:1],sum(not z[i]['fingers'] for i in missing),
          'maxGap,xy,tcp mm',*[q(1000*v) for v in (max(o(x)['clearance'] for x in xs),max(math.dist(o(x)['xyz'][:2],o(z[0])['xyz'][:2]) for x in xs),max(math.dist(x['tcp'],z[0]['tcp']) for x in xs))])
def audit(i):
    d=src(i);f,w=files(d);log=lines(next(d.glob('?'*32+'.jsonl')))
    group=lambda k:[e for e in log if e['kind']==k]
    if w:wire(d,f,w,group)
    aa=lines(d/'control/audit.jsonl');assert aa==gz(d/'boundary.jsonl.gz')
    tr=trace(d);n=len(tr);assert n==aa[-1]['end']
    assert all(json.loads(b)['step']==k for k,b in enumerate(tr,1))
    sends=group('dispatch');assert len(sends)==len(aa)-1
    effects={x['execution']:x for x in group('effect')}
    print('steps',n,'motions',[(a['action'],a['end']-a['start'],a['error']) for a in aa[1:]],'effects',len(effects),'last',str(log[-1])[:150])
    for j,e in enumerate(log):
        if e['kind']=='isolated':assert not any(t['kind'] in ('authorized','dispatch') for t in log[j+1:])
    for auth,ex,x,a in zip(group('authorized'),group('execution'),sends,aa[1:],strict=True):
        assert auth['decision']==ex['decision'] and ex['id']==x['execution']
        assert all(auth['target'].get(k)==v for k,v in x['cmd'].items() if k!='hold_steps')
        key=x['execution'];assert key==a['receipt']['execution'] and a['cmd']==x['cmd']
        if a['receipt']['status']=='unknown':
            assert x==sends[-1] and key not in effects
            print('unknown first',a['receipt']['first'])
        else:
            b=effects[key]['result']
            assert b['execution']==key and b['revision']==a['revision'] and b['steps']==a['end']
            assert abs(effects[key]['sim_time']-a['sim_time'])<1e-8
    ld=d/'evaluation/loads.jsonl.gz'; loads=gz(ld) if ld.exists() else []
    if loads:assert len(loads)==25*n
    scans=gz(d/'a11.jsonl.gz');assert len(scans)==25*n+len(aa)
    if 29<=i<=38 and i!=33:
        p=src(28 if i>=37 else 27);k=lines(p/'control/audit.jsonl')[-1]['start']
        assert tr[:k]==trace(p)[:k];print('identical prefix',k)
    for idx,a in enumerate(aa):
        k=a['start']*25; length=a['scans'];assert k==(aa[idx-1]['end']*25 if idx else 0)
        assert length==25*a['receipt']['steps']==a['end']*25-k
        xs=scans[k+idx:k+idx+length+1];assert len(xs)==len(a['samples'])
        for j,(x,s) in enumerate(zip(xs,a['samples'])):
            assert x['key']==[a['receipt']['execution'],a['revision']] and x['terminal']==(j==length)
            assert [*x['index'],x['time'],x['fingers']]==s and abs(x['time']-.002*(k+j))<1e-8
            if loads and j<length:
                l=loads[k+j];assert abs(l['solve_s']-x['time'])<1e-8
                for t in l['contacts']:
                    assert any(p[:4]==t['geom']+t['body'] and abs(p[4]-t['gap_m'])<1e-9 and p[7]==t['address'] for p in x['pairs'])
        if 27<=i<=38 and a['action']=='release':release(a,xs,loads)
        if a.get('source46')=='post54' and i in (40,41):
            assert all({g//2 for g,b,ok in x['fingers'] if b==19 and ok}=={7,8} and not x['objects']['19']['links'] and not x['error'] for x in xs)
            assert aa[idx+1]['from46']==sha(json.dumps(a['state46'],sort_keys=True,allow_nan=False).encode())
            print('partial',a['start'],a['end'],len(xs),a['cmd'],aa[idx+1]['cmd'])
            negatives(a)
    print('verified',i,n*25,len(aa),'loads',len(loads),'terminal19',scans[-1]['objects'].get('19',{}).get('links'))
    if i in (18,24,25,26,43):
        for a in aa[1:]:
            x=next(x for x in scans if x['key'][0]==a['receipt']['execution'] and x['terminal'])
            print('obs-minus-terminal-mm',i,a['end'],q(1000*math.dist(a['end46']['eef'],x['tcp'])))
    if i in (18,24,25,26,43):print('ends',[(a['end46']['eef'],a['end46']['jaw']) for a in aa[1:]])
    if i in (17,20,21,22,23,33):print('results',[(e['cid'],e['status']) for e in group('g2_result')][-5:])
    if i==44:print('equal traces',[t for t in ('FS55','GS06','G2S06','G2S19','G2S42') if trace(D/t)==tr])
def guards():
    import numpy as np
    from types import SimpleNamespace as NS
    from scipy.spatial.transform import Rotation
    from r03g2_sweep import attached,PAD
    from limits13 import check
    from r01_a11_guard import Track
    from r03d_support import tabletop
    from r01_reconcile import digest
    from r03g2_carriage import transferable
    a=lines(src(41)/'control/audit.jsonl')[-2];a['samples'][3][2]=float('nan')
    print('predicate NaN',bool(transferable(a)))
    assert not transferable(a)
    try:digest(a)
    except ValueError:print('whole digest rejects NaN')
    else:raise AssertionError
    size=np.full((max(PAD)+1,3),.002);pos=np.zeros_like(size);pos[list(PAD),1]=[-.02,.02]
    m=NS(ngeom=len(pos),geom_size=size);d=NS(geom_xpos=pos,geom_xmat=np.tile(np.eye(3).reshape(9),(len(pos),1)))
    for gap in (.002,.008):
        points=np.array([[0,y,0] for y in np.linspace(-.018,.018,25)]+[[gap,0,0],[.028,0,0]])
        for b in (.01,.035):
            mask=attached(m,d,points,np.zeros(3),Rotation.identity(),np.full(3,-b),np.full(3,b))
            print('association gap,box,selected,neighbor,far',gap,b,sum(mask),mask[-2],mask[-1])
            assert not mask[-1] and (b>.01 or not mask.any())
    log=lines(next(src(43).glob('?'*32+'.jsonl')))
    st=next(e['state'] for e in log if e['kind']=='sample');cmd=next(e['cmd'] for e in log if e['kind']=='dispatch')
    for upper in (None,st['workspace_upper_z']):
        try:check(cmd['xyz'],st['base_z'],st['surface'],upper=upper)
        except ValueError:assert upper is None
        else:assert upper is not None
        print('range',st['base_z'],st['surface'],cmd['xyz'],upper,'rejected' if upper is None else 'accepted')
    z=gz(src(36)/'a11.jsonl.gz')
    op=[x for x in z if x['action']=='release' and x['time']>=8.349]
    lost=next(x for x in op if not x['objects']['19']['links'] and not x['fingers'])
    for case in ['original','wrong','rise','drift','slide','below','strict']:
        x=copy.deepcopy(lost);x['objects']={int(k):v for k,v in x['objects'].items()}
        t=Track();t.body=19;t.release_origin=np.array(op[0]['tcp']);t.release_span=.008
        if case!='strict':t.release_continuity='supported_open'
        o=x['objects'][19]
        if case=='wrong':o['links']=[21]
        if case=='rise':o['clearance']=.02
        if case=='below':o['clearance']=-.02;o['xyz'][2]-=.02
        if case=='drift':x['tcp'][0]+=.03
        if case=='slide':o['xyz'][0]+=.05;o['rel'][0]+=.05
        print('Track only',case,t.update(x,'release',False))
    for i in (36,37,38):
        z=gz(src(i)/'a11.jsonl.gz')
        for x in (next(x for x in reversed(z) if x['action']=='release'),z[-1]):
            x['objects']={int(k):v for k,v in x['objects'].items()}
            assert tabletop(x,19) and not x['fingers']
            x['pairs']=[([99]+p[1:] if p[0]==6 else p) for p in x['pairs']]
            assert not tabletop(x,19)
        print('table identity +/-',i)
    assert trace(src(37))==trace(src(38))
    print('22=10',trace(src(22))==trace(src(10)),'22=GS18',trace(src(22))==trace(D/'GS18'))
def extra():
    from rua_g2.transfers import joined
    from r03d_place_score import score
    from r03g2_close_resources import accounting
    current=accounting(); prior=json.loads((D/'G2-resources-v2.json').read_bytes())
    for x in (current,prior):
        print('duration s',x['standard_totals_including_S01']['file_span_s'])
    for k in prior:
        if current[k]!=prior[k]:print('v2 delta',k,str(current[k])[:180],str(prior[k])[:180])
    assert current['all_known_totals']==prior['all_known_totals']
    # Corrected aggregator orders by S number; compare order, too.
    assert current==prior
    print('exact v2 incl archived tag order')
    for i in (7,8,20,21,22,23):
        d=src(i);e=next(e for e in lines(next(d.glob('?'*32+'.jsonl'))) if e['kind']=='payload_check')
        r=e['report'];steps=next(v for v in r.values() if isinstance(v,list) and v and isinstance(v[0],dict) and 'table_gap_m' in v[0])
        print('sweep',i,r['clear'],len(steps),r.get('excluded'),min(x['table_gap_m'] for x in steps),sum(x['payload'] for x in steps),sum(x['self_hit'] for x in steps))
        assert r['clear']==(i==22)

    print('v2',accounting()['all_known_totals'])
    for i in (27,28):joined(src(i).name)
    for i in (27,28,36,37,38,44):
        print('strict',i,score(src(i).name))
    pool=[];seen=0
    for p in sorted(D.glob('*/evaluation/loads.jsonl.gz')):
        d=p.parents[1];audit=d/'control/audit.jsonl'
        if not audit.exists():continue
        seen+=1
        for a in lines(audit):
            if a['action']!='release' or not a['samples'][0][3]:continue
            k=a['start']*25
            with gzip.open(p) as f:ls=list(map(json.loads,itertools.islice(f,k-25,k+1)))
            assert len(ls)==26
            if not any(hit[1]==int(ls[0]['target']) for hit in a['samples'][0][3]):continue
            fz=[sum(t['force_N'][2] for t in l['contacts'] if t['role']=='table') for l in ls]
            pool.append((d.name,a['start'],a['cmd'].get('release_continuity'),q(fz[-2]),q(max(fz[:-1])),q(ls[0]['weight_N']),a['receipt']['status']))
    print('preload scan available audit+loads',seen,'release with initial target contact',len(pool))
    for row in pool:print('preload',*row)
if __import__('sys').argv[1:]==['extra']:
    extra()
    raise SystemExit
bad=[]
for i in [-2,-1,0,7,8,10,*range(17,39),*range(40,45)]:
    try:extra() if i==-2 else guards() if i==-1 else audit(i) if i else stats()
    except Exception:
        traceback.print_exc();bad.append(i)
print('exceptions',bad)
if bad:raise SystemExit(1)
