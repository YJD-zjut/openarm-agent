"""No simulation worker. Archived states, actual optics, scripted response, read-only tokenizer."""
import tempfile
from r01_v2_agent import *
from r01_v2_count import usage
from harness01.context import post
root=START.parent
run=Path((root/'v2run/run.log').read_text().splitlines()[0])
direct=Path('runs/5627a8dca80e4249b0f0f1873cca9b61')
for i in range(1,6):
    w=json.loads((root/'v2'/f'p0-{i}.wire' if i<4 else run/('71-red.wire' if i==4 else '71-blue.wire')).read_bytes())
    a={}
    n=count(w,a)
    out=json.loads((root/('p0v2' if i<4 else 'v2ready')/f'{i}.response').read_bytes())
    print('P0',i,a['flat'],n,usage(n,out))
for text in ['.agentview','.','agentview','<|image_pad|>']:
    print(text,post('/tokenize',dict(content=text)))
for group in LIMIT:
    src=Path((root/f'a0run/{group}.log').read_text().splitlines()[0])
    for j,line in enumerate((src/'context.jsonl').read_text().splitlines(),1):
        row=json.loads(line)
        n=count(json.loads((src/(row['wire']+'.wire')).read_bytes()))
        print('V1',group,j,n,usage(n,json.loads((src/f'{j}.response').read_bytes())))
def reject(fn):
    try:fn()
    except (ValueError,KeyError,RuntimeError) as e:print('refusal',str(e))
    else:raise AssertionError
check(28672,67232)
reject(lambda:check(28673,0))
reject(lambda:check(28672,67233))
for a,b,c in [(348,1,349),(350,1,351),(349,1,351),(349,4097,4446),(349,-1,348),(None,1,350)]:
    reject(lambda:usage(349,dict(usage=dict(prompt_tokens=a,completion_tokens=b,total_tokens=c))))
class Packets:
    locked=False
    i=0
    j=0
    def __init__(self,path,direct_b,fault):
        self.run=path
        self.src=direct if direct_b else run
        self.fault=fault
    def gap(self):return np.ptp(self.data['jaw'])
    def frame(self,cmd):
        if cmd is not None:
            if self.fault:raise TimeoutError
            self.j+=1
        ix=self.j*2+int(cmd is None)
        with np.load(self.src/f'{ix}.npz') as f:self.data=dict(f)
        if cmd is None:
            state=json.loads((self.src/'evaluation/trace.jsonl').read_text().splitlines()[int(self.data['steps'])-1])['state']
            np.save(self.run/f'optical-{self.i}.npy',state)
        self.i+=1

def exercise(g,script,direct_b=False,fault=False):
    with tempfile.TemporaryDirectory() as tmp:
        s=Session(Packets(Path(tmp),direct_b,fault),'mock','self',LIMIT[g])
        turns=iter(script)
        sizes=[]
        def send(raw,left):
            w=json.loads(raw)
            a={}
            n=count(w,a)
            if not direct_b:
                step=s.current()['steps']
                if len(w['messages'])==1 or w['messages'][-1]['role']=='user':
                    expected=json.loads((run/f'{step}-red.wire').read_bytes())['messages'][0]['content'][1:]
                    assert w['messages'][-1]['content'][-4:]==expected
            sizes.append((n,a['images']))
            assert not any(v in raw for v in (b'71-red',b'sticker is',b'cream_cheese'))
            t=next(turns)
            m=dict(role='assistant',content='UNKNOWN')
            if t!='end':
                name='move_view' if t in ('A','B') else t
                args={'view':t} if name=='move_view' else {}
                m.update(content=None,tool_calls=[dict(type='function',id=f'call_{len(sizes)}',
                         function=dict(name=name,arguments=json.dumps(args)))])
            return 200,json.dumps(dict(model='qwen4',choices=[dict(message=m,finish_reason='stop' if t=='end' else 'tool_calls')],
                    usage=dict(prompt_tokens=n,completion_tokens=32,total_tokens=n+32))).encode()
        try:
            assert trial(s,g,time.monotonic()+600,send)=='UNKNOWN'
            assert len(sizes)==len(script)
            if len(script)==5:assert [x[1] for x in sizes]==[2,2,4,4,6]
            print(g,script,sizes,s.current()['steps'],sum(n+4096 for n,_ in sizes))
        finally:
            if fault:assert s.unknown and len(sizes)==1
            s.close()
for g in LIMIT:exercise(g,['end'],g=='fixed')
exercise('choice',['A','observe','B','observe','end'])
exercise('choice',['B','read_body_state','observe','end'],True)
exercise('choice',['A','read_body_state','end'])
exercise('choice',['observe']*7+['end'])
reject(lambda:exercise('choice',['A','A']))
reject(lambda:exercise('review',['B']))
reject(lambda:exercise('choice',['A'],fault=True))
