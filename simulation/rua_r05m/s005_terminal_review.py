"""Monitor independent original S005 terminal evidence. No simulation imports."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sys
import tarfile
import xml.etree.ElementTree as ET


def sha(raw):return hashlib.sha256(raw).hexdigest()


def main(archive, manifest):
    meta=json.loads(manifest.read_bytes())
    assert sha(archive.read_bytes())==meta['archive_sha256'] and archive.stat().st_size==meta['size']
    data={}
    with tarfile.open(archive)as tar:
        for entry in tar:
            if entry.isdir():continue
            p=PurePosixPath(entry.name)
            assert entry.isfile()and not p.is_absolute()and '..'not in p.parts and entry.name not in data
            data[entry.name]=tar.extractfile(entry).read()
    assert set(data)==set(meta['original_sha256'])
    for k,v in data.items():assert sha(v)==meta['original_sha256'][k]
    def rows(name):return [json.loads(l)for l in data[name].splitlines()]
    name,=[n for n in data if n.endswith('.jsonl')and '/'not in n and n!='io.jsonl']
    ledger=rows(name);owner=ledger[0]['id'].rsplit('/',1)[0]
    assert [e['id']for e in ledger]==[owner+'/'+str(i+1)for i in range(len(ledger))]
    assert ledger[-1]['kind']=='end'and ledger[-1]['locked']and ledger[-1]['unknown']
    follow,=[e for e in ledger if e['kind']=='research_followup']
    references=[e for e in ledger[:ledger.index(follow)]
                if e['kind']=='sample'and e['state']['id']==follow['state_id']]
    assert references
    assert all(e['state']==references[-1]['state']for e in references)
    reference=references[-1]
    t0=reference['state']['time']
    physical=rows('evaluation/a11.jsonl')
    initial=min((r for r in physical if r['time']>=t0),key=lambda r:r['time'])
    final=physical[-1]
    bad=next(r for r in physical if r.get('contact_invalid_since'))
    assert bad['index']==[7,19]and bad['error']=='payload collision'
    assert bad['key']==[meta['execution'],'panda-bound-2']
    pairs=[p for p in bad['pairs']if set(p[2:4])=={19,21}]
    assert pairs
    supported=[]
    held=[]
    for r in physical:
        if r['time']<t0 or r['time']>=bad['time']:continue
        fingers={v[0]for v in r['fingers']if v[1]==21 and v[2]}
        if fingers&{14,15}and fingers&{16,17}and not r['objects']['21']['links']:
            held.append(r)
    assert held
    execution,=[e for e in ledger if e['kind']=='execution'and e['id']==meta['execution']]
    decision,=[e for e in ledger if e['kind']=='decision'and e['id']==execution['decision']]
    dispatch,=[e for e in ledger if e['kind']=='dispatch'and e['execution']==meta['execution']]
    assert decision['intent']['args']['frame']=='world'
    assert decision['intent']['args']['xyz_m']==dispatch['cmd']['xyz']==[0,0,0.06]
    control=rows('control/audit.jsonl')[-1]
    assert control['receipt']['execution']==meta['execution']and control['receipt']['status']=='unknown'
    assert control['receipt']['first']['sample']==bad['index']
    assert control['receipt']['stop_confirmed']is None
    assert data['evaluation/boundary.jsonl']==data['control/audit.jsonl']
    root=ET.fromstring(data['actual.xml'])
    names={str(i+1):b.attrib.get('name')for i,b in enumerate(root.find('worldbody').iter('body'))}
    assert names['14'].endswith('leftfinger')and names['17'].endswith('finger_joint2_tip')
    responses={}
    for turn in [419,420,421]:
        wire=json.loads(data[f'{turn}.wire']);response=json.loads(data[f'{turn}.response'])
        responses[turn]=dict(wire_sha256=sha(data[f'{turn}.wire']),response_sha256=sha(data[f'{turn}.response']),
                             message=response['choices'][0]['message'],usage=response.get('usage'))
    result=dict(contributor='Monitor',independent_reviewer='Monitor',original_executor='Scientist',
        archive_sha256=meta['archive_sha256'],verified_files=len(data),ledger_events=len(ledger),
        task_boundary=dict(event=follow,measured_time=t0,first_sample_time=initial['time'],
                           identical_preceding_state_references=len(references)),
        xml_body_names=names,initial_target_z=initial['objects']['21']['xyz'][2],
        pre_anomaly_bilateral_no_support_samples=len(held),
        pre_anomaly_max_target_rise_mm=1000*(max(r['objects']['21']['xyz'][2]for r in held)-initial['objects']['21']['xyz'][2]),
        first_anomaly=dict(time=bad['time'],index=bad['index'],execution=bad['key'],
                           contacts=pairs,target_xyz=bad['objects']['21']['xyz']),
        decision=decision,dispatch=dispatch,terminal_receipt=control['receipt'],
        terminal_state_time=final['time'],original_answers=[e for e in ledger if e['kind']=='answer'],
        last_responses=responses,
        scope='Original-byte, body-name, causal-order, physical contact and task-bounded effect review only. XML is read, not compiled; collision risk and stop state remain unknown. Sparse three-wire handoff cannot certify earlier model observations or whole-trial token cost. No new generation/integration or changed score.')
    (Path(os.environ['R04_OUTPUT'])/'audit.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print('verified files',len(data),'physical rows',len(physical),'pre-anomaly rise mm',result['pre_anomaly_max_target_rise_mm'])
    print('first',bad['time'],bad['index'],'pair bodies',[p[2:4]for p in pairs],'unknown retained')


if __name__=='__main__':main(*map(Path,sys.argv[1:]))
