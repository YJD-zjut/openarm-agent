"""Session-local, evidence-only Robot API. Never writes MoveIt or infers a grasp."""
from collections import OrderedDict
from copy import deepcopy
import hashlib
import json
import threading
import time

import numpy as np
from .scene_geometry import View
from .segment import segment, png_mask, predict


def relation(left, right):
    a,b = left['source'],right['source']
    if a['frame'] != b['frame'] or (a['frame']!='openarm_body_link0' and a['revision']!=b['revision']):
        raise ValueError('no_common_frame')
    if a['source']!=b['source']:
        raise ValueError('cannot_compare_replay_to_live')
    if 'geometry' not in left or 'geometry' not in right:
        raise ValueError('insufficient_geometry_for_relation')
    delta = np.subtract(right['geometry']['visible_centroid_m'],left['geometry']['visible_centroid_m'])
    return dict(frame=a['frame'], right_minus_left_m=delta.tolist(), distance_m=float(np.linalg.norm(delta)),
                same_snapshot=a['snapshot_id']==b['snapshot_id'], fused=False,
                caveat='Visible centroid difference includes occlusion, timing, possible motion and calibration error.')


def shadow(view, mask, object_id, *, extend_to_support=False):
    """One snapshot replacement proposal. No negative evidence or live map mutation."""
    start = time.perf_counter()
    if view.source['frame']!='openarm_body_link0':
        raise ValueError('base_transform_required')
    obj = view.geometry(mask)
    plane,_ = view.support(exclude=mask)
    lo,hi = np.array(obj['aabb_m'])
    model = 'visible_inliers'
    if extend_to_support:
        from .scene_grasp import fit_target
        surface,dims,_,_ = fit_target(view,mask)
        top = np.asarray(surface['footprint_base_m'])
        bottom = top - np.asarray(surface['normal_base'])*dims[2]
        corners = np.vstack([top,bottom])
        if not np.isfinite(corners).all():
            raise ValueError('invalid_box_completion')
        lo = np.minimum(lo,corners.min(0))
        hi = np.maximum(hi,corners.max(0))
        model = 'union_visible_and_planar_box_hypothesis'
    # One representation per target. Keep other points, including potential robot returns.
    # Segmentation leakage rejected by the depth filter remains an obstacle.
    kept,_ = view.inliers(mask)
    rest = view.xyz[view.valid & ~kept]
    local = (rest-plane['origin_m'])@np.array(plane['axes_columns'])
    inside = (np.abs(local[:,:2])<.45).all(1)&(local[:,2]>.008)&(local[:,2]<.5)
    residual = rest[inside]
    resolution = .025
    keys = np.unique(np.floor(residual/resolution).astype(int),axis=0)
    centers = (keys+.5)*resolution
    # Drop only cells fully contained by the target box.
    duplicate = ((centers-resolution/2>=lo)&(centers+resolution/2<=hi)).all(1)
    centers = centers[~duplicate]
    digest = hashlib.sha256(json.dumps([view.source,object_id,model,resolution],sort_keys=True).encode()+mask.tobytes()+
                            centers.tobytes()+lo.tobytes()+hi.tobytes()).hexdigest()
    return dict(version=digest, target_model=model, mode='shadow', applied=False, planning_authority=False,
        source=view.source, target_id=object_id, box_center_m=((hi+lo)/2).tolist(),
        box_dimensions_m=np.maximum(hi-lo,.001).tolist(), residual_voxel_m=resolution,
        residual_centers_m=centers.tolist(), residual_count=len(centers),
        exclusions='Outside observed support window and target inliers. No robot filtering without paired model.',
        blockers=['partial_geometry','unknown_space','self_filter_unverified','attachment_not_reconciled'],
        elapsed_s=time.perf_counter()-start)


class SceneEngine:
    def __init__(self, store, calibration):
        self.store = store
        self.calibration = calibration
        self.records = OrderedDict()
        self.lock = threading.RLock()

    def view(self,snapshot_id,camera):
        snap = self.store.get(snapshot_id)
        frame = snap['frames'][camera]
        if frame.get('camera_name') != camera or snap.get('snapshot_id',snapshot_id)!=snapshot_id:
            raise ValueError('scene_capture_identity_mismatch')
        if not frame.get('depth_bytes') or not frame.get('image_bytes') or not frame.get('valid'):
            raise ValueError('valid_paired_rgbd_required')
        return View(snapshot_id,frame,self.calibration)

    def remember(self, view, description, roi=None, threshold=.5, same_object_as=None, prediction=None):
        info, masks = segment(view,description,roi,threshold,prediction=prediction)
        if same_object_as and (info["instances"]!=1 or same_object_as not in self.records):
            raise ValueError('identity_link_requires_one_instance_and_known_observation')
        entries = []
        for mask,stats in masks[:32]:
            identity = json.dumps([view.source,description,roi,info['backend'],
                                   info.get('threshold')],sort_keys=True,allow_nan=False)
            uid = hashlib.sha256(identity.encode()+mask.tobytes()).hexdigest()[:24]
            row = dict(measurement_id=uid,object_id=uid,description=description,source=deepcopy(view.source),
                       visibility='seen_at_capture_only',attachment='unknown',
                       segmentation=info,roi_xyxy=deepcopy(roi),**stats)
            try:
                row['geometry'] = view.geometry(mask)
            except ValueError as exc:
                row['geometry_error'] = str(exc)
            if same_object_as:
                if uid == same_object_as:
                    raise ValueError('self_link_is_not_new_evidence')
                old = self.records[same_object_as][0]
                if old['source']['source']!=view.source['source']:
                    raise ValueError('cannot_link_replay_to_live')
                row.update(object_id=old['object_id'],linked_by_agent=same_object_as,association_verified=False)
                if 'geometry' in old and 'geometry' in row:
                    row['comparison'] = relation(old,row)
            entries.append((uid,row,mask))
        for uid,row,mask in entries:
            if uid not in self.records:
                self.records[uid] = row,np.packbits(mask),mask.shape
            elif same_object_as and self.records[uid][0]['object_id']!=row['object_id']:
                raise ValueError('conflicting_identity_link')
            self.records.move_to_end(uid)
        while len(self.records)>128:
            self.records.popitem(last=False)
        return dict(source=view.source, segmentation=info, truncated=info["instances"]>32,
                    measurements=[self.summary(uid) for uid,_,_ in entries],
                    absence_proven=False)

    def summary(self,uid):
        row = self.records[uid][0]
        return {key:row[key] for key in ('measurement_id','object_id','description','bbox_xyxy',
            'mean_mask_response','visibility','attachment','geometry_error','comparison') if key in row} | {
            'revision':row['source']['revision'],'camera':row['source']['camera'],
            'snapshot_id':row['source']['snapshot_id']}

    def call(self, operation, **args):
        with self.lock:
            return deepcopy(self._call(operation, **args))

    def _call(self, operation, **args):
        if operation=='scene':
            return dict(history=[self.summary(uid) for uid in self.records],
                        scope='Last 128 session measurements. Missing or evicted objects are unknown.')
        if operation in ('object','relation','collision','grasp_geometry'):
            uid = args['measurement_id']
            row,bits,shape = self.records[uid]
            mask = np.unpackbits(bits,count=int(np.prod(shape))).reshape(shape).astype(bool)
            if operation=='object':
                return dict(**row,mask_png=png_mask(mask) if args.get('include_mask') else None)
            if operation=='relation':
                return relation(row,self.records[args['other_id']][0]) | dict(
                    sources=[row['source'],self.records[args['other_id']][0]['source']])
            view = self.view(row['source']['snapshot_id'],row['source']['camera'])
            if view.source != row['source']:
                raise ValueError('source_changed')
            if operation=='grasp_geometry':
                from .scene_grasp import preview
                return preview(view,mask,row)
            proposal = shadow(view,mask,row['object_id'],extend_to_support=args.get('extend_to_support',False))
            proposal['measurement_id'] = uid
            if not args.get('include_voxels'):
                proposal.pop('residual_centers_m')
            return proposal
        view = self.view(args.pop('snapshot_id'),args.pop('camera'))
        if operation=='segment_many':
            queries = args['descriptions']
            if not isinstance(queries,list) or len(set(queries))!=len(queries):
                raise ValueError('distinct_query_list_required')
            predictions = predict(view,queries)
            previous = self.records.copy()
            try:
                groups = [self.remember(view,q,threshold=args.get('threshold',.5),prediction=pred)
                          for q,pred in zip(queries,predictions)]
            except Exception:
                self.records = previous
                raise
            for group in groups:
                group.pop('source')
            return dict(source=view.source,groups=groups,overlap_resolved=False)
        if operation=='segment':
            return self.remember(view,**args)
        if operation=='surface':
            plane,height = view.support(footprint=args.get('footprint_m',.06))
            if args.get('include_heightmap'):
                plane['height_m'] = np.where(np.isfinite(height),height,None).tolist()
            return dict(source=view.source,plane=plane)
        if operation=='pixel':
            return dict(source=view.source,xyz_m=view.pixel(args['uv']))
        if operation=='view':
            return dict(source=view.source, valid_fraction=float(view.valid.mean()))
        raise ValueError('unknown_scene_operation')


def schema():
    def vector(n):
        return dict(type='array',minItems=n,maxItems=n,items=dict(type='integer',minimum=0))
    fields = dict(snapshot_id=dict(type='string',pattern='^[a-f0-9]{32}$'),
        camera=dict(enum=['d415','d435']), uv=vector(2), roi=vector(4),
        description=dict(type='string',minLength=1,maxLength=160),
        descriptions=dict(type='array',items=dict(type='string',minLength=1,maxLength=160),
                          minItems=1,maxItems=4,uniqueItems=True),
        threshold=dict(type='number',exclusiveMinimum=0,exclusiveMaximum=1),
        footprint_m=dict(type='number',minimum=.01,maximum=1),
        include_heightmap=dict(type='boolean'),include_mask=dict(type='boolean'),
        extend_to_support=dict(type='boolean',description='Expand shadow bounds by a fitted planar box down to inferred support. Fails if unsupported. Never authorizes motion.'),
        include_voxels=dict(type='boolean'))
    for key in ('measurement_id','other_id','same_object_as'):
        fields[key]=dict(type='string',pattern='^[a-f0-9]{24}$')
    view=['snapshot_id','camera']
    rules = {'scene':([],[]),'view':(view,[]),'pixel':(view+['uv'],[]),
        'surface':(view,['footprint_m','include_heightmap']),
        'segment_many':(view+['descriptions'],['threshold']),
        'segment':(view+['description'],['roi','threshold','same_object_as']),
        'object':(['measurement_id'],['include_mask']),
        'grasp_geometry':(['measurement_id'],[]),
        'collision':(['measurement_id'],['include_voxels','extend_to_support']),
        'relation':(['measurement_id','other_id'],[])}
    cases=[]
    for name,(required,optional) in rules.items():
        keys=['operation']+required+optional
        cases.append({'properties':{'operation':{'const':name}},
                      'required':required,'propertyNames':{'enum':keys}})
    return dict(type='object',required=['operation'],additionalProperties=False,
                properties=dict(operation=dict(enum=list(rules)),**fields),oneOf=cases)


def model_schema():
    """Keep parameter discovery flat. The server still checks the strict union."""
    result = schema()
    result.pop('oneOf')
    for key in ('operation','camera'):
        result['properties'][key]['type']='string'
    result['properties']['measurement_id']['description']='Use an exact measurement_id returned by segment, segment_many or scene. Object identity can span multiple observations.'
    result['properties']['other_id']['description']='Second measurement_id for relation. Distance compares visible centroids only.'
    return result
