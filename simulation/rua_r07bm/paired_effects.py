"""Read-only paired diagnostics. Preserve failed metadata/pixel equality tests."""
import json
import os
from pathlib import Path

import numpy as np

from .effects import audit


def main(extra_pairs=()):
    out = Path(os.environ['R04_OUTPUT'])
    jobs = out.parent
    labels = ['BL1','BL2R','BL3','BL4','BL5','BL5R','BL6','BL7','BL8','BL9']
    labels += list(dict.fromkeys(tag for pair in extra_pairs for tag in pair if tag not in labels))
    rows = {}
    for name in labels:
        r = audit(jobs/('M05-R07'+name))
        assert r['intervention_matched'] == (name != 'BL5')
        rows[name] = r
    def image(r):
        base = Path('runs')/r['run']
        rev = r['receipt']['selected_revision']
        e, = [e for e in map(json.loads,(base/'stream.jsonl').read_bytes().splitlines())
              if e['revision'] == rev]
        with np.load(base/'stream'/e['file'], allow_pickle=False) as z:
            return z['rgb'], z['z'], z['T'], z['K']
    report = {}
    for x,y in [('BL1','BL2R'),('BL3','BL4'),('BL2R','BL8'),('BL4','BL9'),('BL2R','BL5'), *extra_pairs]:
        a,b = rows[x],rows[y]
        check = dict(identical_spec=a['spec']==b['spec'],
                     identical_registration_case=a['spec']['case']==b['spec']['case'],
                     same_geom_config=all(a['spec'][k]==b['spec'][k] for k in ('layout','config','geom')),
                     same_physical_inputs=all(a[k]==b[k] for k in (
                         'prefix_count','prefix_state_sha256','prefix_contacts_sha','material_records')),
                     same_physics_file=a['physics_sha']==b['physics_sha'],
                     same_contacts_file=a['contacts_sha']==b['contacts_sha'],
                     exact_selected_png=a['receipt']['selected_image_sha']==b['receipt']['selected_image_sha'],
                     read_ms=[row['receipt']['delivery_ms'] for row in (a,b)],
                     wall_s=[row['wall_s'] for row in (a,b)])
        if y in ('BL8','BL9','BL5') or (x,y) in extra_pairs:
            l,r = image(a),image(b)
            diff = np.abs(l[0].astype(np.int16)-r[0])
            check.update(max_channel_change=int(diff.max()), different_rgb_pixels=int(np.any(diff,axis=2).sum()),
                         mean_channel_change=float(diff.mean()), same_depth=np.array_equal(l[1],r[1]),
                         same_calibration=all(np.array_equal(s,t) for s,t in zip(l[2:],r[2:])),
                         same_selected_revision=a['receipt']['selected_revision']==b['receipt']['selected_revision'],
                         same_history_median_m=a['placement']['observed_point']==b['placement']['observed_point'])
        report[x+'-'+y] = check
        print(x, y, 'same physics, PNG', check['same_physics_file'],check['exact_selected_png'],
              'pixel changes', check.get('different_rgb_pixels'), 'same label',check['identical_spec'])
    (out/'pairs.json').write_text(json.dumps(report, indent=2, allow_nan=False))
    (out/'samples.json').write_text(json.dumps(rows, indent=2, allow_nan=False))
    return rows


if __name__=='__main__':
    main()
