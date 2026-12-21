"""Recompute legacy physical criteria from original compact evidence in scratch."""
import json,sys,tempfile
from pathlib import Path
from evaluate import evaluate
from rua_e.tasks import grade
from r04_peer_autonomy import review


def main(root,manifest):
    audit=review(root,manifest)
    out=[]
    for original in sorted((root/'runs').iterdir()):
        read=lambda name:json.loads((original/(name+'.json')).read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/original.name;p.mkdir()
            for f in original.iterdir():
                if f.name in ('layers.json','evaluation.json'):continue
                (p/f.name).symlink_to(f.resolve(),target_is_directory=f.is_dir())
            report=evaluate(p)
            cfg=read('config');case,goal=cfg['case'].split('-')
            result=grade(case,goal,cfg,report)
        saved=read('layers')
        # Same evaluation, compare target and non-target physical fields only.
        assert result['target']==saved['physical']['target']
        assert result['wrong_lift']==saved['physical']['wrong_lift']
        out.append(dict(run=original.name,strict=result['physical'],target=result['target'],
                        wrong_lift=result['wrong_lift'],saved_target_exact=True,
                        source='original qpos and contacts, existing legacy criteria',
                        unverified='independent solver-force reconstruction, physical truth beyond recorded criteria'))
    return dict(manifest_verified=audit['verified'],missing=audit['missing'],results=out)

if __name__=='__main__':print(json.dumps(main(Path(sys.argv[1]),sys.argv[2]),indent=2,allow_nan=False))
