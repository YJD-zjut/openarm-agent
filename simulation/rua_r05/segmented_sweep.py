"""Validate existing SAM3 outputs against a fixed capture; enumerate every candidate."""
import json
from pathlib import Path
from hashlib import sha256
import numpy as np
from PIL import Image
from rua_r05.observed_sweep import points,intervals

def require(v,message):
    if not v:raise ValueError(message)

def evaluate(inputs,output):
    inputs,output=Path(inputs),Path(output)
    manifest=json.loads((inputs/'inputs.json').read_bytes())
    raw=(inputs/'r05-frame-225.npz').read_bytes()
    require(sha256(raw).hexdigest()==manifest['packet_sha256'],'capture hash')
    with np.load(inputs/'r05-frame-225.npz',allow_pickle=False) as z:packet=dict(z)
    rows=[]
    for camera in ('agentview','robot0_eye_in_hand'):
        image=inputs/(camera+'.png')
        require(sha256(image.read_bytes()).hexdigest()==manifest['files'][image.name],'image hash')
        require(np.array_equal(np.asarray(Image.open(image)),packet[camera]),'RGB pairing')
        arrays=[];counts=[]
        for index,query in enumerate(('blue cube','yellow rectangular box')):
            prefix=output/(camera+'-'+str(index))
            meta=json.loads(prefix.with_suffix('.json').read_bytes())
            require(meta['query']==query and meta['case']==camera and
                meta['request_id']=='R05D143/'+camera+'/'+str(index),'request source')
            require(meta['image_sha256']==manifest['files'][image.name] and
                meta['score_threshold']==.5 and meta['mask_threshold']==.5,'image/config')
            source=meta['source']
            require(source['run']=='a7ffc51b554c45a5be01bbd308611ceb' and
                source['step']==int(packet['step']) and source['sim_s']==float(packet['time'])
                and source['camera']==camera,'capture identity')
            with np.load(prefix.with_suffix('.npz'),allow_pickle=False) as z:masks=z['masks']
            require(masks.dtype==bool and masks.shape==(meta['instances'],*packet[camera+'_z'].shape),'mask shape')
            require(sha256(masks.tobytes()).hexdigest()==meta['mask_array_sha256'],'mask hash')
            require([int(m.sum()) for m in masks]==meta['pixels'],'pixel counts')
            require(len(meta['scores'])==len(meta['boxes_xyxy'])==len(masks),'candidate count')
            require(meta['physical_identity'] is None and meta['grasp_authorized'] is False,'scope')
            arrays.append([points(packet,camera,m) for m in masks])
            counts.append(len(masks))
        pairs=[]
        delta=np.array([.1006,.002,.02])-packet['eef']
        for i,a in enumerate(arrays[0]):
            for j,b in enumerate(arrays[1]):
                row=dict(blue_candidate=i,yellow_candidate=j,valid_points=[len(a),len(b)])
                row.update(intervals(a,b,delta) if len(a) and len(b) else dict(status='insufficient measured surface'))
                pairs.append(row)
        rows.append(dict(camera=camera,instances=counts,pairs=pairs))
    return dict(source_step=int(packet['step']),rows=rows,
        scope='All segmentation hypotheses, no selected identity. Visible AABB overlap only, no clearance or action authority.')
