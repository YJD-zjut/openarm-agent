"""One offline entry point for archived R04 Panda records. Never dispatches."""
import argparse,json
from pathlib import Path
from r03g_ledger import audit


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('tags',nargs='*',help='Omit to audit all archived R04S jobs')
    p.add_argument('--local-full',action='store_true',help='Also require original full runs at recorded local paths')
    a=p.parse_args()
    tags=a.tags or sorted(f.name[:-9] for f in Path('r03c_data').glob('R04S*-job.json'))
    if not tags:raise ValueError('no archived jobs found')
    rows=[]
    for tag in tags:
        if not tag.startswith('R04S') or not tag[4:].isdigit():raise ValueError('R04 archived identity required')
        data=audit(tag,a.local_full)
        job=json.loads(Path('r03c_data',tag+'-job.json').read_bytes())
        if 'exit=' not in job['exit'] or 'version=' not in job['start']:raise ValueError('missing terminal job receipt')
        rows.append(dict(tag=tag,steps=data['steps'],requests=data['requests'],tokens=data['tokens'],job=job['start'].splitlines()[0]))
    print(json.dumps(dict(scope='archive integrity only; neither task-success nor physical-safety assessment',
                         local_full=a.local_full,records=rows,
                         totals={k:sum(r[k] for r in rows) for k in ('steps','requests','tokens')}),indent=2))

if __name__=='__main__':main()
