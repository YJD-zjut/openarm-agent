"""Local only, identical J controller and observation contract."""
from natural18j import Higher,run,cases,directory
from pathlib import Path
import sys,time,json
fresh={'J6':(1841,31),'P5':(1842,18)}
for k,(n,i) in fresh.items():cases[k]=n,cases[k[0]][1],i
M=Path('../../v18m')
def task(mode,k):
 t=Higher(mode,k)
 t.system+=' 空手定位自动附带该区域抓取预览，无需另查；动作完成自动返回新快照fresh_snapshot和双相机图像。预览不证明身份，运动完成不证明任务完成。'
 return t
if __name__=='__main__':
 for k in sys.argv[1:]:
  t=time.monotonic()
  run(k,experiment=task('MA',k))
  print(k,time.monotonic()-t,flush=True)
