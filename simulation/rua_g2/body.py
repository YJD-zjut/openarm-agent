"""Single-writer OpenArm simulation. Selection measures a point; only the guard sees owners."""
from copy import deepcopy
import hashlib
import numpy as np
import mujoco as mj
from backend import uid, put
from plan import contact_name
from general09 import patches
from rua_f.autonomy import Instrumented
from rua_g2.sweep import Sweep
from rua_g.geometry import vector, inspect

OFFSET = [0, 0, .0134202646484]  # V233 URDF estimate, not hand calibration
CONFIG = dict(contact_center=dict(translation_tcp_m=OFFSET, source='urdf_derived'))


def candidates(layout, qpos, center):
    return [k for k, a in layout.items() if np.linalg.norm(qpos[a:a+3]-center) < .017]


class Bound(Sweep,Instrumented):
    def __init__(self, cfg):
        self.targets = {}
        self.previews = {}
        self.active = None
        self.scene_state = None
        super().__init__(cfg)

    def inspect_scene(self):
        if self.cfg.get('no_patches'):
            self.views = {n:[] for n in self.frames}
            self.stamp = self.snap
            return {n:None for n in self.frames}
        return super().inspect_scene()

    def current(self, sid):
        if (not sid or sid != self.snap or sid != self.stamp or
                self.scene_state != (self.d.time, self.d.qpos.tobytes(), len(self.ops))):
            raise ValueError('stale_snapshot')

    def measure(self, snapshot_id, camera, pixel=None, center_base_m=None, index=None, box=None):
        self.current(snapshot_id)
        obs = self.cameras_by_id[snapshot_id, camera]
        i = obs.identity
        if (i.snapshot_id,i.state_id,i.camera,i.time_s,i.frame) != (
                snapshot_id,snapshot_id,camera,self.d.time,'base'):
            raise ValueError('identity_mismatch')
        if index is not None:
            if pixel is not None or center_base_m is not None or type(index)!=int or not 0<=index<len(self.views[camera]):
                raise ValueError('inconsistent_patch')
            item = self.views[camera][index]
            if item['edge']:
                raise ValueError('incomplete_patch')
            yy,xx = self.members[camera][index]
            j = np.argmin(np.linalg.norm(obs.view.xyz[yy,xx]-item['top'],axis=1))
            pixel = [int(xx[j]),int(yy[j])]
            center_base_m = self.association_center(item)
        if pixel is None:
            raise ValueError('select_pixel_or_index')
        x,y = pixel
        roi = obs.region(box if box is not None else [x,y,x+1,y+1], snapshot_id)
        l,t,r,b = roi['source_box']
        if not (type(x) is int and type(y) is int and l<=x<r and t<=y<b and obs.view.valid[y,x]):
            raise ValueError('invalid_or_occluded_pixel')
        T = self.frames[camera][2]
        point = vector(obs.view.xyz[y,x])
        calib = hashlib.sha256(obs.K.tobytes()+T.tobytes()).hexdigest()
        if calib != self.calibration[camera]:
            raise ValueError('calibration_changed')
        return dict(source=obs.provenance(snapshot_id),calibration_sha256=calib,
                    pixel=[x,y],box=box,box_center_px=[(l+r-1)/2,(t+b-1)/2],
                    surface_base_m=point.tolist(),index=index,full_width_m=None,
                    assumed_center_base_m=None if center_base_m is None else vector(center_base_m).tolist(),
                    center_source='box_on_table' if index is not None else
                    ('caller_hypothesis' if center_base_m is not None else 'unknown'),
                    limitation='One visible sample, not whole ROI identity, clearance or contact permission.')

    def owner(self, sample):
        # Privileged simulation guard only. No nearest-object fallback or label in replies.
        src = sample['source']
        cam = src['camera']
        x,y = sample['pixel']
        ids = self.visible_ids[cam]
        labels = ids[y:y+1,x] if sample['index'] is None else ids[self.members[cam][sample['index']]]
        owners = {contact_name(self.m,int(g)) if k==mj.mjtObj.mjOBJ_GEOM and g>=0 else None
                  for g,k in np.unique(labels,axis=0)}
        name = owners.pop() if len(owners)==1 else None
        center = sample['assumed_center_base_m']
        if center is not None and name in self.layout and candidates(self.layout,self.d.qpos,center)==[name]:
            return name

    def select(self, **args):
        sample = self.measure(**args)
        key = uid()
        self.targets[key] = (deepcopy(args),deepcopy(sample))
        put(self.run/(key+'.selection.json'),sample)
        return dict(contact_ref=key,**sample)

    def verified(self, key):
        if key not in self.targets:
            raise ValueError('missing_current_reference')
        args,sample = self.targets[key]
        if self.measure(**args)!=sample:
            raise ValueError('measurement_changed')
        owner = self.owner(sample)
        if owner is None:
            raise ValueError('association_uncertain')
        return owner, sample['assumed_center_base_m']

    def get_robot_snapshot(self):
        self.targets.clear()
        self.previews.clear()
        out = super().get_robot_snapshot()
        self.scene_state = self.d.time,self.d.qpos.tobytes(),len(self.ops)
        self.calibration = {n: hashlib.sha256(self.cameras_by_id[self.snap,n].K.tobytes()
                            +T.tobytes()).hexdigest() for n,(_,_,T) in self.frames.items()}
        # Same renderer, same visibility, no integration. Collision envelopes can be
        # invisible in the optical render; a first ray hit is not pixel provenance.
        self.visible_ids,self.members = {},{}
        self.renderer.enable_segmentation_rendering()
        try:
            for cam,frame in self.frames.items():
                self.renderer.update_scene(self.d,camera=cam)
                self.visible_ids[cam] = self.renderer.render().copy()
                members = self.members[cam] = []
                if not self.cfg.get('no_patches') and patches(frame,cam,members=members)!=self.views[cam]:
                    raise ValueError('surface_changed')
        finally:
            self.renderer.disable_segmentation_rendering()
        if self.active:
            # Internal composite rephotograph. Reject inconsistent fresh matches before descent.
            matches = self.inspect_scene()
            if matches['d435']:
                for cam,item in matches.items():
                    if item:
                        sample = self.measure(self.snap,cam,index=self.views[cam].index(item))
                        if self.owner(sample)!=self.active[0]:
                            raise ValueError('reacquisition_conflict')
                self.active = self.active[0],self.association_center(matches['d435'])
        return out

    def preview(self,snapshot_id,view,index,destination=None):
        self.current(snapshot_id)
        # Trial edits are private, including on exhausted search or exception.
        # Missing and explicitly unknown are distinct for downstream geometry.
        had_height = 'grasp_height' in vars(self)
        old = {k:self.__dict__.get(k) for k in ('focus','latest','grasp_height','plans','view_plans')}
        self.plans = {}
        try:
            out = super().preview(snapshot_id,view,index,destination)
            for row in out['options']:
                self.previews[row['preview_id']] = (snapshot_id,view,index)
            old['plans'].update(self.plans)
            old['view_plans'] = {**(old['view_plans'] or {}),**self.view_plans}
            return out
        finally:
            self.__dict__.update(old)
            if not had_height:
                vars(self).pop("grasp_height", None)

    def arm_contact(self):
        if not self.active or self.planner.allowed:
            raise ValueError('association_uncertain')
        owner,center = self.active
        self.latest = vector(center)
        if candidates(self.layout,self.d.qpos,self.latest)!=[owner]:
            raise ValueError('association_uncertain')
        super().arm_contact()

    def dispatch(self, tool, **args):
        prior = len(self.ops)
        ref = args.pop('contact_ref',None)
        try:
            try:
                if tool=='execute_robot_action' and args.get('gripper_command')=='close':
                    self.current(args.get('snapshot_id'))
                    self.active = self.verified(ref)
                elif ref is not None:
                    raise ValueError('reference_only_for_close')
                elif tool=='execute_grasp_attempt':
                    key = args.get('preview_id')
                    if key not in self.previews:
                        raise ValueError('stale_preview')
                    sid,cam,j = self.previews[key]
                    sample = self.measure(sid,cam,index=j)
                    owner = self.owner(sample)
                    if not owner:
                        raise ValueError('association_uncertain')
                    self.active = owner,None
                    self.focus = self.views[cam][j]
                    self.grasp_height = self.focus['height']
                elif tool=='execute_pose':
                    self.current(args.pop('snapshot_id'))
                    plan_id = args['plan_id']
                    if plan_id not in self.plans:
                        # The current snapshot was checked above. Absence here
                        # does not establish that the ID was never issued.
                        return dict(dispatched=False, error='stale_plan',
                                    plan_reference='not_in_current_registry',
                                    snapshot_current_at_check=True)
                    record = self.plans[plan_id]
                    if not isinstance(record, (tuple, list)) or len(record) != 4 or type(record[1]) is not int:
                        return dict(dispatched=False, error='stale_plan',
                                    plan_reference='invalid_record',
                                    snapshot_current_at_check=True)
            except ValueError as exc:
                return dict(dispatched=False,error=str(exc))
            result = super().dispatch(tool,**args)
            if ref:
                result['intent']['contact_ref'] = ref
            if len(self.ops)>prior and self.planner.allowed and not self.planner.payload:
                # A failed close/release cannot leave a reusable contact lease.
                self.locked = result['halted'] = True
            return result
        finally:
            self.active = self.focus = self.latest = None

    def plan_center(self,snapshot_id,center_base_m,closing_base=None,approach_base=None):
        self.current(snapshot_id)
        out,q = inspect(self.m,self.d.qpos,CONFIG,center_base_m,closing_base,approach_base,
                        with_solution=True)
        out.pop('sampled_conflicts',None)
        out.update(snapshot_id=snapshot_id,operation_number=len(self.ops),offset_tcp_m=OFFSET,
                   limitation='URDF estimate. No contact permission. Execution checks path again.')
        if q is not None:
            out['load_checked'] = bool(self.planner.payload)
            out['dispatchable'] = not self.planner.check(self.d,[self.d.qpos[9:16],q])
            if out['dispatchable']:
                key = uid()
                self.plans[key] = self.snap,len(self.ops),q,np.array(out['achieved_tcp'])
                out['plan_id'] = key
        return out
