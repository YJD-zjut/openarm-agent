import sys,json
from pathlib import Path
import numpy as np,cv2
sys.path.insert(0,'scripts')
from analyze_mit_tracking_offline import decode_command,decode_feedback
out=Path('results/mit_diagnosis_20261111'); rows=[]
for l in Path('logs/short_Y_entry_20261111_01/raw_can.jsonl').open():
 r=json.loads(l);i=r['id'];d=bytes.fromhex(r['data']);j=i-16 if 17<=i<=23 else i
 if not 1<=j<=7 or len(d)!=8:continue
 v=45 if j<=2 else 10 if j<=4 else 30;t=54 if j<=2 else 28 if j<=4 else 10
 if 17<=i<=23 and d[0]&15==j: z=decode_feedback(d,v,t,j);kind='feedback'
 elif 1<=i<=7 and d[:7]!=b'\xff'*7:z=decode_command(d,v,t);kind='command'
 else:continue
 rows.append(dict(t=r['t'],joint=j,kind=kind,**z))
rows+=json.loads((out/'entry_hold.json').read_text())['rows']
result={'offline_only':True,'joints':{},'camera':{}}
for j in range(1,8):
 a=[r for r in rows if r['joint']==j and r['kind']=='feedback' and r['t']>=673.855384647];c=[r for r in rows if r['joint']==j and r['kind']=='command' and r['t']>=673.855384647]
 bins=[]
 for lo,hi in [(674,678),(678,682),(682,686),(693,695),(695,697),(697,699),(699,701),(701,703)]:
  b=[r for r in a if lo<=r['t']<hi]
  if b:bins.append({'time':[lo,hi],'n':len(b),'q_mean':float(np.mean([r['q'] for r in b])),'q_span':float(np.ptp([r['q'] for r in b])),'effort_mean':float(np.mean([r['effort'] for r in b]))})
 result['joints'][str(j)]={'bins':bins,'command_unique':{k:sorted(set(r[k] for r in c)) for k in ['q','kp','kd','v_code']},'ff_span':float(np.ptp([r['ff'] for r in c]))}
cap=out/'observation_static';fs=[json.loads(l) for l in (cap/'frames.jsonl').open()];first=cv2.imread(str(cap/fs[0]['rgb']),0)
# Visible rigid metal patches; exclude hand, cables, rotating light and background.
for name,boxes in {'gripper':[(1025,280,1080,330),(890,328,938,348),(1088,252,1138,279)],'background':[(640,455,850,640),(450,370,540,430)]}.items():
 mask=np.zeros(first.shape,np.uint8)
 for x0,y0,x1,y1 in boxes:mask[y0:y1,x0:x1]=255
 p=cv2.goodFeaturesToTrack(first,100,.02,5,mask=mask);ref=p.copy();active=np.arange(len(p));prev=first;series=[]
 for f in fs:
  g=cv2.imread(str(cap/f['rgb']),0);n,s,_=cv2.calcOpticalFlowPyrLK(prev,g,p,None);b,bs,_=cv2.calcOpticalFlowPyrLK(g,prev,n,None);ok=(s[:,0]>0)&(bs[:,0]>0)&(np.linalg.norm(b[:,0]-p[:,0],axis=1)<.5);active=active[ok];p=n[ok];prev=g
  delta=p[:,0]-ref[active,0];series.append({'t':f['host_monotonic'],'tracks':len(p),'median_delta_px':np.median(delta,axis=0).tolist()})
 result['camera'][name]={'boxes':boxes,'series':series,'median_delta_span_px':np.ptp([x['median_delta_px'] for x in series],axis=0).tolist()}
result['limitations']=['Hand visibly adjacent to right wrist in first image; contact/external force cannot be excluded or asserted from this capture.','Camera covers only 696.092..700.044 seconds; not the whole hold or its endpoint.','Image displacement is not calibrated TCP displacement; tracked metal patches are not a complete rigid-body metrology target.','Gap between separately logged motion and independent hold is unobserved here.']
(out/'hold_drift_review.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2)[:15000])
