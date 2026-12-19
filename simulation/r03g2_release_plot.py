"""Original integrated samples only. No simulator or inference calls."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import json,gzip
from r03g_compare import rows,root
from r03f_alignment import pair,channels
def plot():
    fig,ax=plt.subplots(3,1,figsize=(8,7),sharex=True)
    for tag in ('G2S27','G2S35','G2S36'):
        r=rows(tag)
        last=max(x['key'][0] for x in r if x['action']=='release') if False else next(x['key'][0] for x in reversed(r) if x['action']=='release')
        loads=list(map(json.loads,gzip.open(root/tag/'evaluation/loads.jsonl.gz')))
        sample=[]
        for x,y in zip((i for i in r if not i['terminal']),loads,strict=True):
            pair(x,y)
            if x['key'][0]!=last:continue
            v=channels(y,[0,0,1])
            sample.append((x['time'],1000*x['objects']['19']['clearance'],v[0],v[1],len({a for a,b,ok in x['fingers'] if ok and b==19}),bool(x['error'])))
        start=sample[0][0]
        t=[(x[0]-start)*1000 for x in sample]
        ax[0].plot(t,[x[1] for x in sample],label=tag)
        ax[1].plot(t,[x[3] for x in sample],label=tag)
        ax[2].plot(t,[x[4] for x in sample],label=tag)
        first=next((t[i] for i,x in enumerate(sample) if x[5]),None)
        if first is not None:
            for a in ax:a.axvline(first,alpha=.25,linestyle='--')
    for a,label in zip(ax,['Object-table geometry gap (mm)','Solved upward table force (N)','Contacting finger body count']):
        a.set_ylabel(label);a.grid(alpha=.2)
    ax[0].legend();ax[2].set_xlabel('Time from first release sample (ms)')
    fig.suptitle('Fixed pre-release state, recorded samples only\nDashed lines are first guard faults; curves end at actual stop')
    fig.tight_layout()
    fig.savefig(root/'G2-release.svg')
if __name__=='__main__':plot()
