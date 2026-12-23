"""Independent exact-source isolated child controls; no actual tool dispatcher."""
import ast,hashlib,json,os,subprocess,sys
from pathlib import Path

def main(cache):
    out=Path(os.environ['R04_OUTPUT']);ref='bd46c865c1565d5a8ec11aff0c1b22c4c7fa7f16';paths={'old':'simulation/r03c_child.py','candidate':'simulation/rua_r05/results/D135/candidate-child.py'};sources={}
    for tag,name in paths.items():
        raw=subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':'+name]);(out/(tag+'.py')).write_bytes(raw);sources[tag]=raw
    tree=ast.parse(sources['candidate']);changed=0
    for node in ast.walk(tree):
        if isinstance(node,ast.Tuple):
            before=len(node.elts);node.elts=[x for x in node.elts if not (isinstance(x,ast.Attribute) and isinstance(x.value,ast.Name) and x.value.id=='ast' and x.attr=='GeneratorExp')];changed+=before-len(node.elts)
    assert changed==1 and ast.dump(tree)==ast.dump(ast.parse(sources['old']))
    cases=[('max','result=max(p[4] for p in saved["points"])',3),('sum','result=sum(p[4] for p in saved["points"])',6),('filtered','result=min(p[4] for p in saved["points"] if p[4]>1)',2),('nested','result=sum(x*y for x in [1,2] for y in [3,4])',21),('lazy','unused=(call("forbidden_write") for x in [1]); result=7',7),('rpc','result=sum(call("read", key=x)["v"] for x in [1,2])',6),('listcomp','result=max([p[4] for p in saved["points"]])',3),('get','result=saved.get("fallback", 8)',8)]
    negatives=[('attribute','result=(x for x in [1]).gi_frame'),('import','import os'),('open','result=open("/tmp/no")'),('getattr','result=getattr(saved,"x")'),('private','result=__builtins__'),('indirect','f=max;result=f([1])')]
    results=[]
    def run(tag,code):
        child=subprocess.Popen([sys.executable,'-I','-S',str(out/(tag+'.py'))],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        child.stdin.write(json.dumps(dict(code=code,saved=dict(points=[[0,0,0,0,z] for z in [1,2,3]])))+'\n');child.stdin.flush();calls=[]
        while True:
            line=child.stdout.readline()
            if not line:raise RuntimeError(child.stderr.read())
            row=json.loads(line)
            if 'call' not in row:break
            calls.append(row);assert row['call']=='read';child.stdin.write(json.dumps(dict(v=row['args']['key']*2))+'\n');child.stdin.flush()
        child.stdin.close();rc=child.wait();assert rc==0
        return dict(answer=row,calls=calls,exit=rc)
    for name,code,value in cases:
        both={tag:run(tag,code) for tag in sources}
        assert both['candidate']['answer']==dict(result=value)
        if name in ('listcomp','get'):assert both['old']==both['candidate']
        else:assert both['old']['answer']==dict(error='ValueError: GeneratorExp') and not both['old']['calls']
        if name=='rpc':assert len(both['candidate']['calls'])==2
        if name=='lazy':assert not both['candidate']['calls']
        results.append(dict(case=name,code=code,results=both))
    for name,code in negatives:
        both={tag:run(tag,code) for tag in sources};assert all('error' in x['answer'] and not x['calls'] for x in both.values());results.append(dict(case=name,code=code,results=both))
    audit=dict(contributor='Monitor',peer_fixed=ref,sources={k:hashlib.sha256(v).hexdigest() for k,v in sources.items()},whole_ast_only_generator_node_added=True,cases=results,model_calls=0,physical_integrations=0,scope='28 real isolated CPU child executions; exact source AST and syntax/RPC stubs only. No real robot, server, model generation, actual S023 program replay or certification of 19 rejection records. Deferred effects are explicit, sandbox broad security not certified. No in-flight code modified.')
    (out/'audit.json').write_text(json.dumps(audit,indent=2));print('exact one-node candidate differential and 28 isolated child controls passed')

if __name__=='__main__':
    import sys
    main(sys.argv[1])
