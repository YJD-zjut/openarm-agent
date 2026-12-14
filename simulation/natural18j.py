from route18j import Higher,Test,run,cases
from rounds18i import directory
new={'J4':(1831,16),'J5':(1832,43),'P4':(1833,39)}
for k,(n,i) in new.items():cases[k]=n,cases[k[0]][1],i
if __name__=='__main__':
    for k in new:
        for mode in (['JB','JC'] if k!='J5' else ['JC','JB']):
            t=(Higher if mode=='JC' else Test)(mode,k)
            t.system+=' 空手定位自动附带该区域抓取预览，无需另查；动作完成自动返回新快照fresh_snapshot和双相机图像。预览不证明身份，运动完成不证明任务完成。'
            run(k,experiment=t)
