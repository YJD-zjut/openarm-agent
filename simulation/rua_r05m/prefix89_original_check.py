"""Independent immutable in-flight prefix reconciliation, not a terminal score."""
import ast,copy,hashlib,json,os,subprocess,sys
from pathlib import Path

def main(cache):
    out=Path(os.environ['R04_OUTPUT']);ref='93680ecbb838c216ac3f53f18922f97bcb544299';prefix='simulation/rua_r05/results/S023-prefix89/'
    def get(ref,path):return subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':'+path])
    raw=get(ref,prefix+'ledger-prefix.jsonl');wire=get(ref,prefix+'89.wire');e=list(map(json.loads,raw.splitlines()));w=json.loads(wire)
    assert e[-1]['kind']=='preflight' and e[-1]['turn']==89 and hashlib.sha256(wire).hexdigest()==e[-1]['wire']
    ids=[x['id'] for x in e];assert len(ids)==len(set(ids))
    follow=next(i for i,x in enumerate(e) if x['kind']=='research_followup');goal=e[follow]['id']
    src={x['result']['execution']:x['result'] for x in e[follow:] if x['kind']=='receipt' and x['result'].get('execution') and x['result'].get('physical_feedback')}
    mark='Historical execution boundaries for this goal only. TCP/contact samples, not object identity, current state or task verdict. ';shown,_=json.JSONDecoder().raw_decode(w['messages'][2]['content'].split(mark,1)[1]);assert len(shown)==len(src)==2 and {x['execution'] for x in shown}==set(src)
    prior={x['execution'] for x in e[:follow] if x['kind']=='dispatch'};assert not prior.intersection(src)
    for r in shown:
        s=src[r['execution']];b=r['historical_boundary_only'];body=s['body'];assert r['status']==s['status']
        assert b['step']==body['steps'] and b['sim_s']==body['time'] and b['eef_world_m']==body['eef'] and b['gap_m']==body['gap_m'] and b['contact_checks']==body['contact_checks']
        assert set(r)=={'execution','status','historical_boundary_only'} and set(b)<={'stop','action','step','sim_s','eef_world_m','gap_m','contact_checks','command'}
    projections=[x for x in e if x['kind']=='task_boundary_projection'];assert len(projections)==18 and projections[-1]['selected'] and projections[-1]['goal']==goal
    delivered=[];current=None
    for x in e:
        if x['kind']=='preflight':current=(x['turn'],x['wire'])
        if x['kind']=='delivery':
            assert current is not None and x['wire']==current[1] and x['accepted_response']
            delivered.append(current[0])
    assert len(delivered)==88 and max(delivered)==88 and 89 not in delivered
    failures=[];intents={x['cid']:(i,x) for i,x in enumerate(e) if x['kind']=='g2_intent'}
    for i,x in enumerate(e):
        if x['kind']!='receipt' or x.get('result',{}).get('output',{}).get('error')!='ValueError: GeneratorExp':continue
        start,req=intents[x['call_id']];assert req['tool']=='workspace' and req['parent'] is None
        tree=ast.parse(req['args']['code']);assert any(isinstance(n,ast.GeneratorExp) for n in ast.walk(tree))
        assert x['result']['status']=='not_started' and x['result']['components']==[] and x['result']['dispatched_executions']==[]
        assert not any(z['kind'] in ('component','dispatch') for z in e[start:i])
        failures.append(dict(call_id=x['call_id'],intent_id=req['id'],receipt_id=x['id'],code_sha256=hashlib.sha256(req['args']['code'].encode()).hexdigest()))
    assert len(failures)==19 and len({x['call_id'] for x in failures})==19
    turn=0;program=None
    for x in e:
        if x['kind']=='preflight':turn=x['turn']
        if turn==55 and x['kind']=='g2_intent' and x['tool']=='workspace':assert program is None;program=x['args']['code']
    assert program is not None
    replay=json.loads(get('67f97e1c','simulation/rua_r05/results/D136/replay.json'));measurements=replay[1]['reads'];assert len(measurements)==30
    old=get('67f97e1c','simulation/rua_r05/results/D136/original-child.py');new=get('bd46c865','simulation/rua_r05/results/D135/candidate-child.py');(out/'old.py').write_bytes(old);(out/'candidate.py').write_bytes(new)
    def run(tag,correct_description):
        p=subprocess.Popen([sys.executable,'-I','-S',str(out/(tag+'.py'))],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        p.stdin.write(json.dumps(dict(code=program,saved={},output_alias=True))+'\n');p.stdin.flush();count=0
        while True:
            line=p.stdout.readline()
            if not line:raise RuntimeError(p.stderr.read())
            r=json.loads(line)
            if 'call' not in r:break
            assert r['call']=='surface_point' and r['args']==measurements[count]['query'];value=copy.deepcopy(measurements[count]);count+=1
            if correct_description:value['types']['world_delta_m']='world vector m from snapshot TCP to visible surface; frame=world_delta adds xyz_m to current TCP. Recompute after motion.'
            p.stdin.write(json.dumps(value)+'\n');p.stdin.flush()
        p.stdin.close();assert p.wait()==0
        return dict(subreads=count,result=r)
    baseline=run('old',False);candidate=run('candidate',False);corrected=run('candidate',True)
    assert baseline==dict(subreads=0,result={'error':'ValueError: GeneratorExp'})
    assert candidate['subreads']==30 and candidate==corrected and candidate['result']==replay[1]['result']
    audit=dict(contributor='Monitor',peer_fixed_prefix=ref,ledger_sha256=hashlib.sha256(raw).hexdigest(),wire89_sha256=hashlib.sha256(wire).hexdigest(),goal=goal,visible_boundaries=shown,prior_goal_executions_excluded=len(prior),projection_events=18,only_turn89_payload_supplied=True,last_delivery_turn_in_prefix=88,turn89_delivery_not_proved_by_preflight=True,actual_recorded_generator_refusals=failures,program55_recorded_code_sha256=hashlib.sha256(program.encode()).hexdigest(),original_child=baseline,candidate_on_scientist_diagnostic_measurements=candidate,corrected_metadata_output_equal=True,model_calls=0,physical_integrations=0,scope='Raw prefix independently proves two current-goal boundaries in prepared89 input and19 engine rejections before subdispatch; does not prove89 service/model receipt, all18 projected inputs delivered or19 errors received by model. Actual recorded55 code independently replayed on Scientist diagnostic measurement JSON, not original22 RGB-D; correcting type description leaves this program result unchanged. Metadata mismatch is not a numeric-cause finding. No terminal S023 score or new physics/model request.')
    (out/'audit.json').write_text(json.dumps(audit,indent=2));print('prefix89 boundaries,19 actual recorded refusals and noncausal metadata differential reconciled')

if __name__=='__main__':
    import sys
    main(sys.argv[1])
