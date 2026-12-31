"""Optional read-only delegation. Model text never becomes a shell argument."""
import hashlib
import json
import subprocess
import time

import cv2
import numpy as np
from openarm_mcp.segment import segment

WEIGHTS = 'd00ca85d6b859f9d07b7cfb8ef26fe9771cb275b34c9368f2ecf603139307f55'
WORKER = '1469d0fa7080d19925d8eba43212b3d0b5ad40d7f5b150daab97f2693c171b45'
COMMAND = ("cd /data/vla/YJD_rua && printf '%s  tmp/dm-clipseg-worker.py\n' "
           + WORKER + " | sha256sum -c --status - && "
           "CUDA_VISIBLE_DEVICES='' envs/vlm-s9/bin/python -I -B tmp/dm-clipseg-worker.py")


def decode(raw, shape):
    header, data = raw.split(b'\n', 1)
    meta = json.loads(header)
    if meta['weights_sha256'] != WEIGHTS or meta['query_count'] != shape[0]:
        raise ValueError('wrong_model_or_count')
    p = np.frombuffer(data, '<f4').reshape(shape)
    if not np.isfinite(p).all() or p.min() < 0 or p.max() > 1:
        raise ValueError('invalid_probability')
    return meta, p


def delegate(o, queries, archive, *, link=None, local=None):
    if not isinstance(queries, list) or not 1 <= len(queries) <= 4 or any(
            not isinstance(q, str) or not 0 < len(q.strip()) <= 160 for q in queries):
        raise ValueError('invalid_queries')
    archive.mkdir(parents=True, exist_ok=False)
    ok, png = cv2.imencode('.png', o.view.image)
    if not ok:
        raise ValueError('encode')
    wire = json.dumps(queries).encode() + b'\n' + png.tobytes()
    (archive/'input.bin').write_bytes(wire)
    start = time.monotonic()
    if local is None:
        result = subprocess.run(['ssh', '-oBatchMode=yes', '-oRemoteCommand=none', '-T',
                                 'evorua', COMMAND], input=wire, capture_output=True, timeout=90)
        worker=WORKER
    else:
        result,worker=local(wire)
    (archive/'stderr').write_bytes(result.stderr)
    (archive/'output.bin').write_bytes(result.stdout)
    result.check_returncode()
    meta, probs = decode(result.stdout, (len(queries), *o.view.depth.shape))
    meta.update(worker_total_s=time.monotonic()-start,
                input_sha256=hashlib.sha256(wire).hexdigest(), worker_sha256=worker)
    results = []
    overlay = o.rgb.copy()
    index = 0
    for query, p in zip(queries, probs):
        info, masks = segment(o.view, query, prediction=(p, meta))
        regions = []
        for mask, features in masks:
            index += 1
            key = hashlib.sha256((o.identity.snapshot_id+o.identity.camera).encode()+mask.tobytes()).hexdigest()
            item = dict(region_id=key, display_label=f'R{index}', features=features,
                        semantic_object_id=None)
            try:
                item['visible_geometry'] = o.geometry(mask)['geometry']
            except ValueError as e:
                item['geometry_error'] = str(e)
            if link is not None:
                item["evidence"] = link(mask)
            regions.append(item)
            contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(overlay, contours, -1, (255,255,255), 1)
            cv2.putText(overlay, item['display_label'], tuple(contours[0][0,0].tolist()),
                        cv2.FONT_HERSHEY_SIMPLEX, .45, (255,255,255), 1)
        results.append(dict(backend=info, max_response=float(p.max()), regions=regions))
    out = dict(source=o.provenance(), results=results, new_capture=False,
               uncertainty='Text-conditioned proposals only. Missing masks do not prove absence. '
               'Masks can overlap, include background or robot. Visible surfaces only. '
               'Components below 20 pixels omitted; at most 32 returned per query.')
    (archive/'report.json').write_text(json.dumps(out, indent=2, allow_nan=False))
    cv2.imwrite(str(archive/'overlay.png'), overlay[:,:,::-1])
    return out, overlay

TOOL = dict(type='function', function=dict(
    name='segment', description='CLIPSeg text-conditioned full-image masks and visible RGB-D geometry. '
    'Choose 1–4 short descriptions. No new capture, no verified object IDs.',
    parameters=dict(type='object', additionalProperties=False, required=['camera','queries'],
                    properties=dict(camera=dict(type='string',enum=['d415','d435']),
                                    queries=dict(type='array', minItems=1, maxItems=4,
                                                 items=dict(type='string',minLength=1,maxLength=160))))))
