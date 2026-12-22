"""Offline signed contact-force accounting over original solved records."""
import gzip
import hashlib
import json
import os
import sys
from collections import defaultdict
from pathlib import Path


def main():
    path=Path(sys.argv[1]);groups=defaultdict(list);last=None
    source=path/'solve.jsonl.gz'
    with gzip.open(source,'rt') as stream:
        for line in stream:
            row=json.loads(line)
            if row['target']!='block0':continue
            contacts=row['contacts'];signed={}
            for role in ('hand','table','other'):
                signed[role]=sum(c['force_N'][2] for c in contacts if c['role']==role and c['force_N'] is not None)
            residual=row['mass_kg']*((row['z_post_m_s']-row['z_pre_m_s'])/(row['post_s']-row['solve_s'])+9.81)-sum(signed.values())
            gaps=[c['gap_m'] for c in contacts if c['role']=='table']
            record=dict(solve_s=row['solve_s'],post_s=row['post_s'],signed_world_z_N=signed,
                        table_min_gap_m=min(gaps) if gaps else None,
                        independent_balance_residual_N=residual,original=row)
            groups[row['stage']].append(record);last=record
    result=dict(run=path.name,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),stages={},last=last,
        limitation='Original solved pre-integration contact states. Signed vertical force is not sum of magnitudes. No exact original planner rejection pair was journaled; rule compatibility does not establish unique root cause or justify weaker protection.')
    for stage,rows in groups.items():
        result['stages'][stage]=dict(rows=len(rows),first_s=rows[0]['solve_s'],last_s=rows[-1]['solve_s'],
            min_table_gap_m=min((r['table_min_gap_m'] for r in rows if r['table_min_gap_m'] is not None),default=None),
            minimum_signed_hand_world_z_N=min(r['signed_world_z_N']['hand'] for r in rows),
            max_balance_residual_N=max(abs(r['independent_balance_residual_N']) for r in rows),last=rows[-1])
    Path(os.environ['R04_OUTPUT'],'support.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({stage:{k:v for k,v in r.items() if k!='last'} for stage,r in result['stages'].items()},indent=2))


if __name__=='__main__':main()
