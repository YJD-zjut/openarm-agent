import socket,os,json,time,sys
from pathlib import Path
def api(method,data=None):
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(os.environ['XDG_RUNTIME_DIR']+'/rua18d.sock')
        s.sendall(json.dumps([method,data]).encode()+b'\n')
        return json.loads(s.makefile('rb').read())
def load(p):return json.loads(p.read_text())
def payload(case):
    r=Path('runs')
    p=r/load(r/('A18c/D2/run.json' if case=='basket' else 'B18c/D1/run.json'))['run']
    d=load(p/('13.request.json' if case=='basket' else '11.request.json'))
    if case=='basket':d['messages']=load(p/'history.json')
    for m in d['messages']:m.pop('reasoning_content',None)
    if case=='near':
        m=d['messages'][-1]
        z=load(r/'near18d/D1/run.json')['surface']
        x=json.loads(m['content']);x['additional_visible_table_region']=z
        m['content']=json.dumps(x)
    return d
if __name__=='__main__':
    cloud=sys.argv[1].startswith('cloud')
    clarify=sys.argv[1].endswith('2')
    if not cloud:from agent import local
    folder=Path('../../v18d/release')/sys.argv[1];folder.mkdir()
    for case in (['basket','near','original'] if clarify else ['original','near','basket']):
        d=payload(case)
        if clarify:
            f=next(t['function'] for t in d['tools'] if t['function']['name']=='place_on_support')
            f['description']+=' target_id 可引用当前快照的定位 id 或 additional_visible_table_region.id（如有）。以区域中心 XY 和可见 high_m 计算上方释放位置，先预检，超限拒绝。没有固定 high_m 分类阈值；净空、实际支撑和物体稳定性未经保证。'
        if cloud:
            d['model']='gpt-6.3-astra'
            d['max_completion_tokens']=d.pop('max_tokens')
            d.pop('temperature')
        (folder/(case+'.request.json')).write_text(json.dumps(d))
        t=time.monotonic()
        status,r=api('chat/completions',d) if cloud else (200,local(d))
        dt=time.monotonic()-t
        if isinstance(r,dict) and 'choices' in r:
            print(case,round(dt,2),str(r['choices'][0]['message'].get('tool_calls'))[:250],flush=True)
        else:
            print(case,status,str(r)[:130],flush=True)
        (folder/(case+'.response.json')).write_text(json.dumps(dict(response=r,elapsed=dt,status=status)))
        if status!=200:break
