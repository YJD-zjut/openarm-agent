from rounds18i import Bundle,run
from segment18e import Segment

class Contact(Segment):
    contact_section=True

class Test(Bundle):
    sim_class=Contact

if __name__=='__main__':
    for k in ['J3','P3','C3','J']:
        t=Test('IV',k)
        t.system+=' 空手定位自动附带该区域抓取预览，无需另查；动作完成自动返回新快照fresh_snapshot和双相机图像。预览不证明身份，运动完成不证明任务完成。'
        run(k,experiment=t)
