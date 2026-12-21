"""Frozen file reconciliation only. Do not invoke evaluate(), which rewrites output."""
import os,sys,json
from pathlib import Path
from rua_e.tasks import grade
out=Path(os.environ['R04_OUTPUT'])
for k,root in zip(['13','34'],sys.argv[1:],strict=True):
    for tag in ('ABCD' if k=='13' else 'AB'):
        p=Path(root)/(out.parent/f'R04M-RA{k}{tag}'/'log').read_text().split()[1]
        read=lambda n:json.loads((p/(n+'.json')).read_bytes())
        cfg=read('config')
        e=read('evaluation')
        g=grade(*cfg['case'].split('-'),cfg,e)
        assert g['physical']==read('layers')['registered']
        assert e['placed']==any(v['placed'] and v['color']=='red' for v in e['objects'])
        print(k,tag,cfg['case'],g['target']['color'],'legacy_red_placed',e['placed'],
              'target_registered',g['physical'],'legacy_other_disturbance',e['other_disturbance'],
              'actual_other_disturbance',g['disturbed'])
