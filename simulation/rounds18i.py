"""Only observation and read-only preview bundling. No automatic actuation."""
from run18f import Review,run,cases,R,read
from pathlib import Path
import sys,json,time
from fixtures18f import directory

new={'J3':(1821,37),'P3':(1822,28),'C3':(1823,41)}
for k,(n,i) in new.items():cases[k]=n,cases[k[0]][1],i

class Bundle(Review):
    bundled_images=True
    def call(self,s,n,a,e):
        z=super().call(s,n,a,e)
        if n=='locate_object' and s.carry is None and z.get('id'):
            try:z['preview']=s.preview(z['id'])
            except ValueError as err:z['preview_error']=str(err)
        if n in ('execute_grasp_attempt','place_on_support') and z.get('status')=='motion_completed' and not s.locked:
            z=dict(z)
            try:
                z['fresh_snapshot']=super().call(s,'get_robot_snapshot',{},e)
                z['refresh_required']=False
            except ValueError as err:z['snapshot_error']=str(err)
        return z

def trial(mode,k):
    t=(Review if mode=='IB' else Bundle)(mode,k)
    if mode!='IB':
        t.system+=' 空手定位自动附带该区域抓取预览，无需另查；动作完成自动返回新快照fresh_snapshot和双相机图像。预览不证明身份，运动完成不证明任务完成。'
    if mode=='IE':
        t.system+=' 历史局部经验（单例，非要求）：'+Path('memory18i.txt').read_text().strip()
    run(k,experiment=t)
if __name__=='__main__':
    for k in sys.argv[1:]:
        for mode in (['IB','II'] if k in ['J','P3'] else ['II','IB']):
            trial(mode,k)
