import sys,json,time
from pathlib import Path
R=Path('runs')
def cases(part):
 return range(2500,2518) if part=='fit' else range(2518,2534)
def fixture(i):return R/'cross14'/str(i)
def generate(part):
 from capture14 import scene
 for i in cases(part):
  scene(fixture(i),2500+(i-2500)//2,i%2,offset=0 if i<2502 else 11 if part=='fit' else 31)
def run(i):
 from branches14 import execute
 for s in ('LR' if i%2==0 else 'RL'):
  r=execute(i,s)
  with (R/f'{i}{s}.json').open('x') as f:json.dump(r,f)
def score(part):
 from oracle13 import report,OffScreenRenderEnv
 out={}
 for i in cases(part):
  env=OffScreenRenderEnv(bddl_file_name=str(fixture(i)/'task.bddl'),camera_heights=384,camera_widths=384,camera_depths=True)
  try:
   env.seed(101);env.reset()
   for side in 'LR':
    r=json.loads((R/f'{i}{side}.json').read_text())
    m=report(env,R/r['run'])
    o=[m['objects'][n+'_1'] for n in ('alphabet_soup','tomato_sauce')]
    m['lift']=[j for j,x in enumerate(o) if x['end'][2]-x['start'][2]>.05 and o[1-j]['shift_mm']<=10 and r['result']=='lift_motion']
    out[str(i)+side]=m
  finally:env.close()
 with (R/(part+'.json')).open('x') as f:json.dump(out,f)
if __name__=='__main__':
 op,x=sys.argv[1:]
 if op=='run':run(int(x))
 elif op=='gen':generate(x)
 elif op=='score':score(x)
