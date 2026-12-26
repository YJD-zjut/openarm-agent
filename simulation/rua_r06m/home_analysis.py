"""R06 local evidence figures and raw contact timeline. No policy or physical step."""
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from openarm_mcp.segment import segment
from .release_sequence import OUT,rows,geom,sides,table


def read(path):return json.loads(path.read_bytes())


def regions():
    source=OUT.parent/'M01-R06REGION1'
    report=read(source/'result.json')
    selected=[r for r in report['source'] if r['query']=='blue cube']
    fig,axes=plt.subplots(6,3,figsize=(12,15),layout='constrained')
    measured=[]
    for i,row in enumerate(selected):
        path=source/row['output']
        assert sha256(path.read_bytes()).hexdigest()==row['output_sha256']
        with np.load(path,allow_pickle=False) as f:p,labels=f['probability'],f['labels']
        native=np.asarray(Image.open(source/(str(row['revision'])+'-'+row['camera']+'.png')))
        obj=SimpleNamespace(valid=np.isfinite(p),image=native[:,:,::-1])
        old, masks=segment(obj,row['query'],prediction=(p,dict(source='saved unmodified model response')))
        area=sum(m.sum() for m,_ in masks)
        foreground=int((p>=.5).sum())
        assert foreground==sum(r['pixels'] for r in row['result']['regions'])
        measured.append(dict(revision=row['revision'],camera=row['camera'],sim_s=row['time_s'],
            old_eligible=old['instances'],old_returned=len(masks),old_pixels=int(area),
            new_regions=row['result']['total_components'],all_pixels=foreground,
            omitted_pixels=foreground-int(area)))
        axes[i,0].imshow(native)
        axes[i,0].set_title(f"{row['camera']} r{row['revision']} sim {row['time_s']:.3f}s\nOriginal captured RGB")
        axes[i,1].imshow(p,vmin=0,vmax=1,cmap='magma')
        axes[i,1].set_title('CLIPSeg response to blue cube\nUncalibrated model probability')
        axes[i,2].imshow(native)
        if foreground:
            axes[i,2].contour(p,levels=[.5],colors=['yellow'],linewidths=.7)
        axes[i,2].set_title(f"All components {row['result']['total_components']}\nOld returned {len(masks)}")
        for ax in axes[i]:ax.set_axis_off()
    fig.savefig(OUT/'regions.png',dpi=105)
    plt.close(fig)
    return dict(measurements=measured,negative_query_counts=[r['result']['total_components'] for r in report['source'] if r['query']=='banana'],
        scope='Offline professional response, not target truth. Original PNGs retained unchanged at source.')


def contact(n):
    root,=(OUT.parent/f'I01-R06PACKS{n}/R06S{n:03d}').glob('?'*32)
    audits=list(rows(root/'control/audit.jsonl'));last=audits[-1];key=last['receipt']['execution']
    raw=[r for r in rows(root/'evaluation/a11.jsonl') if r['key'][0]==key]
    first=next(r for r in raw if r['error'])
    assert first['index']==last['receipt']['first']['sample']
    data=[dict(index=r['index'],terminal=r['terminal'],sim_s=r['time'],tcp_m=r['tcp'],
            object_m=geom(r,21)['xyz'],gap_mm=1000*geom(r,21)['clearance'],
            table_links=geom(r,21)['links'],finger_sides=sides(r,21),error=r['error'],
            sticky_invalid=r.get('contact_invalid_since')) for r in raw]
    error_times=[r['time'] for r in raw if r['error']]
    after=[r for r in raw if r['time']>first['time']]
    restored=next((r for r in after if table(r,21)),None)
    report=dict(run=root.name,command=last['cmd'],receipt=last['receipt'],first_error=data[raw.index(first)],
        first_no_table=next(r for r in data if not r['table_links']),raw_samples=len(raw),
        first_error_to_terminal_s=raw[-1]['time']-first['time'],
        later_table_s=restored['time'] if restored else None,
        later_local_errors_clear=bool(restored and not restored['error']),
        max_gap_mm=max(r['gap_mm'] for r in data),raw=data,
        sources={str(f.relative_to(root)):sha256(f.read_bytes()).hexdigest() for f in
                 (root/'control/audit.jsonl',root/'evaluation/a11.jsonl')},
        scope='Raw integration records. Contact returns do not clear unknown or prove stop, release success, model error or safe resumption.')
    return report


def main():
    result=dict(regions=regions(),releases={str(n):contact(n) for n in (12,13)})
    fig,axes=plt.subplots(2,2,figsize=(12,6),layout='constrained')
    for i,n in enumerate((12,13)):
        report=result['releases'][str(n)];data=report['raw'];t=np.array([r['sim_s'] for r in data])
        axes[i,0].plot(t,[r['gap_mm'] for r in data],label='visible geometry clearance')
        axes[i,0].axhline(0,color='gray',linewidth=.5)
        axes[i,0].set_ylabel('Recorded object clearance / mm')
        axes[i,1].step(t,[bool(r['table_links']) for r in data],where='post',label='table contact present')
        axes[i,1].step(t,[len(r['finger_sides'])/2 for r in data],where='post',label='finger sides / 2')
        for ax in axes[i]:
            ax.axvline(report['first_error']['sim_s'],color='red',linestyle='--',label='first guard error')
            ax.set_xlabel('Simulation time / s');ax.set_title('S'+str(n)+' unknown release tail')
            ax.legend(fontsize=7)
    fig.savefig(OUT/'release-contact.png',dpi=130);plt.close(fig)
    (OUT/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print('regions',result['regions']['measurements'])
    print('contacts',[(n,x['receipt']['first']['sample'],x['raw_samples'],x['later_table_s']) for n,x in result['releases'].items()])


if __name__=='__main__':main()
