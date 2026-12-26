"""Independent source audit of Monitor's JOIN5 report; no simulation or models.

Reported raw-file hashes without corresponding bytes remain unverified.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def blob(repo,ref,path):
    return subprocess.check_output(['git','-C',str(repo),'show',ref+':'+path],stderr=subprocess.DEVNULL)


def review(management, management_ref, common_ref):
    repo=Path(__file__).resolve().parents[2]
    path='research/r06_monitor/I03-JOIN/JOIN5.json'
    raw=blob(management,management_ref,path)
    record=json.loads(raw)
    assert record['role'].startswith('developer synthetic protocol')
    assert (record['real_requests'],record['real_tokens'],record['operations'])==(0,0,0)
    assert [r['goal'] for r in record['provenance']['turns']]==[0,0,1,1,1]
    assert record['review']['historical'] and not any(record['review'][k] for k in
        ('action_snapshot','executed','new_observation'))
    rows=[]
    for path,want in record['imports'].items():
        monitor=hashlib.sha256(blob(repo,record['code'],path)).hexdigest()
        common=hashlib.sha256(blob(repo,common_ref,path)).hexdigest()
        if monitor!=want:raise ValueError('reported import does not match source: '+path)
        rows.append(dict(path=path,reported_sha256=want,monitor_source_sha256=monitor,
                         common_source_sha256=common,same=common==want))
    return dict(report_sha256=hashlib.sha256(raw).hexdigest(),monitor_code=record['code'],
        common_ref=common_ref,imports=rows,all_shared_imports_match=all(r['same'] for r in rows),
        reported_raw_inventory=len(record['evidence']),raw_bytes_independently_rechecked=0,
        reported_sim_s=record['sim_s'],reported_requests=0,reported_operations=0,
        report_checks='Two task windows, retained-history reference and no action authority in reported historical image feedback.',
        scope='Source hashes and report structure independently checked. Reported raw files/images are not present in this handoff, so their hashes and pixel identity are not independently verified here. Unit tests run separately. No autonomous/model/physical task success claim.')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('management',type=Path)
    p.add_argument('--management-ref',required=True);p.add_argument('--common-ref',required=True)
    a=p.parse_args();print(json.dumps(review(a.management,a.management_ref,a.common_ref),indent=2))
