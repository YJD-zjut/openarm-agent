"""Offline diagnostic wrapper; never connected to model or execution.
Usage: python -m rua_r05.plan_image_offline RUN PREVIEW_COUNTERFACTUAL_JSON OUT
"""
import argparse,json,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
from rua_r05.plan_image import draw


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('run',type=Path);a.add_argument('preview',type=Path);a.add_argument('out',type=Path)
    args=a.parse_args();prior=json.loads(args.preview.read_bytes())
    if prior['original_run']!=args.run.name:raise ValueError('wrong run')
    for name,expected in prior['hashes'].items():
        if hashlib.sha256((args.run/name).read_bytes()).hexdigest()!=expected:raise ValueError('source changed '+name)
    sample=prior['sample'];pred=prior['hypothetical_preview']
    record=dict(ref='diagnostic_original_goal',state=sample['state']['id'],snapshot=sample['snapshot_id'],prediction=pred)
    source=dict(state_id=record['state'],snapshot_id=record['snapshot'])
    with np.load(args.run/f"{sample['source_index']}.npz",allow_pickle=False)as z:packet=dict(z)
    before={k:v.copy()for k,v in packet.items()}
    args.out.mkdir(parents=True,exist_ok=False);results=[]
    for cam in ('agentview','robot0_eye_in_hand'):
        image,meta=draw(args.run/'actual.xml',packet,record,pred['joints'],cam,source_snapshot=source)
        Image.fromarray(packet[cam]).save(args.out/(cam+'-raw.png'))
        Image.fromarray(image).save(args.out/(cam+'-projection.png'));results.append(meta)
    for k,v in before.items():
        if not np.array_equal(v,packet[k]):raise ValueError('packet mutated')
    report=dict(contributor='Scientist',executor='Scientist',independent_review=None,
        run=args.run.name,source_preview_sha256=hashlib.sha256(args.preview.read_bytes()).hexdigest(),
        original_packet_unchanged=True,images=results,physical_integrations=0,model_generations=0,
        online_model_delivery=False,execution_authorization=None,
        files={p.name:dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in args.out.glob('*.png')})
    (args.out/'audit.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(run=args.run.name,files=len(report['files']),physical_integrations=0,model_generations=0)))


if __name__=='__main__':main()
