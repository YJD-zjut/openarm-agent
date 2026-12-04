"""Offline compare kernel software-RX and user receive timestamps."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np
from analyze_mit_tracking_offline import decode_command,decode_feedback

def pair(a,b):
    host=(b['host_monotonic_ns']-a['host_monotonic_ns'])*1e-6;kernel=(b['kernel_realtime_ns']-a['kernel_realtime_ns'])*1e-6
    return {'host_gap_ms':host,'kernel_gap_ms':kernel,'host_minus_kernel_gap_ms':host-kernel,'kernel_end_ns':b['kernel_realtime_ns'],'host_end_ns':b['host_monotonic_ns']}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('capture',type=Path);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();assert not a.output.exists();raw=a.capture.read_bytes();rows=[json.loads(l) for l in raw.splitlines()];assert rows
    result={'passive_only':True,'frames':len(rows),'raw_sha256':hashlib.sha256(raw).hexdigest(),'per_id':{},'joint_hold_description':{},'max_rxq_drop_count':max(r['rxq_drop_count'] for r in rows),'clock_offset_span_ms':float(np.ptp([(r['host_wall_ns']-r['host_monotonic_ns'])*1e-6 for r in rows]))}
    delay=np.array([(r['host_wall_ns']-r['kernel_realtime_ns'])*1e-6 for r in rows]);result['software_RX_to_user_delay_ms']={str(p):float(np.percentile(delay,p)) for p in [0,50,95,99,100]}
    for i in sorted(set(r['id'] for r in rows)):
        rr=[r for r in rows if r['id']==i];pairs=[pair(x,y) for x,y in zip(rr,rr[1:])]
        if not pairs:continue
        result['per_id'][str(i)]={'frames':len(rr),'max_host_gap_pair':max(pairs,key=lambda p:p['host_gap_ms']),'max_kernel_gap_pair':max(pairs,key=lambda p:p['kernel_gap_ms']),'host_gaps_gt25ms':sum(p['host_gap_ms']>25 for p in pairs),'kernel_gaps_gt25ms':sum(p['kernel_gap_ms']>25 for p in pairs),'kernel_nonincreasing':sum(p['kernel_gap_ms']<=0 for p in pairs)}
    for j in range(1,8):
        v,t=(45,54) if j<=2 else (10,28) if j<=4 else (30,10);fb=[];cmd=[]
        for r in rows:
            d=bytes.fromhex(r['data'])
            if len(d)!=8:continue
            if r['id']==16+j and d[0]&15==j and not(d[1]==0 and d[2] in (0x33,0x55)):fb.append(decode_feedback(d,v,t,j))
            elif r['id']==j and d[:7]!=b'\xff'*7:cmd.append(decode_command(d,v,t))
        if not fb or not cmd:continue
        result['joint_hold_description'][str(j)]={'states':sorted(set(r['state'] for r in fb)),'actual_span_rad':float(np.ptp([r['q'] for r in fb])),'last_actual':fb[-1]['q'],'reference_span_rad':float(np.ptp([r['q'] for r in cmd])),'last_reference':cmd[-1]['q'],'kp_codes':sorted(set(r['kp_code'] for r in cmd)),'kd_codes':sorted(set(r['kd_code'] for r in cmd)),'v_codes':sorted(set(r['v_code'] for r in cmd)),'ff_codes':sorted(set(r['ff_code'] for r in cmd))}
    result['limitations']=['Kernel software receive timestamp is after USB/driver handling, not physical bus wire time.','A no-event passive window does not retroactively explain the historical event or validate motion.','No runtime thresholds changed; descriptive hold stats are not a new motion admission.'];a.output.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
