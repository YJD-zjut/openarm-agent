"""Reconcile a previous driver's target attachment using current trial evidence."""
from copy import deepcopy
import json
from scene.manager import attachment_geometry, equivalent


def reconcile_previous_target(manager, obj, *, revision, current, stage, preparation_root, bundle_root):
    oid = obj['id']
    world, attached = manager._objects(manager.backend.read())
    if oid not in attached:
        return False
    if stage.get('phase') != 'local' or stage.get('receipt', {}).get('skill') not in ('move_to_observation_pose','retreat_for_observation'):
        raise ValueError('target_attachment_requires_confirmed_new_trial_observation')
    # A cold-start gripper can be closed but empty. Its opening alone cannot
    # prove release. Require the current observation-pose receipt and explicit
    # current target visibility (validated by the caller's original pipeline).
    matches=[]
    for path in preparation_root.glob('continuation_*/scene_state.json'):
        try:
            record=json.loads(path.read_text()).get(oid,{})
            bundle_manifest=bundle_root/path.parent.name/'bundle.json'
            if bundle_manifest.exists():
                manifest=json.loads(bundle_manifest.read_text())
            else:
                # Attachment is committed before Lift planning. A rejected Lift
                # therefore has no bundle, but its revision is preserved in the
                # original hashed snapshot artifacts.
                from openarm_mcp.task_evidence import load
                owners=set()
                grasp_revision=record.get('grasp_evidence_revision')
                if not grasp_revision:
                    continue
                for reference_path in bundle_root.glob('*/decision_evidence_reference.json'):
                    reference=json.loads(reference_path.read_text())
                    if reference.get('revision')!=grasp_revision:continue
                    snapshot,_=load(reference['snapshot_reference'])
                    if any(frame.get('revision')==grasp_revision for frame in snapshot['frames'].values()):
                        parent_manifest=json.loads((reference_path.parent/'bundle.json').read_text())
                        owners.add(parent_manifest['driver_pid'])
                for snapshot_path in (preparation_root.parent/'evidence').glob('*/snapshot.json'):
                    snapshot=json.loads(snapshot_path.read_text())
                    if not any(frame.get('revision')==grasp_revision for frame in snapshot.get('frames',{}).values()):continue
                    folder=snapshot_path.parent
                    from openarm_mcp.task_evidence import sha
                    snapshot,_=load({'snapshot_id':folder.name,'directory':str(folder),
                                     'manifest_sha256':sha(folder/'manifest.json')})
                    reference=(snapshot.get('decision_evidence') or {}).get('reference') or {}
                    if reference.get('source')=='recorded_current_task_observation' and reference.get('replay') is False:
                        owners.add(reference['driver_pid'])
                if len(owners)!=1:continue
                manifest={'driver_pid':owners.pop()}

            if (record.get('state')=='ATTACHED' and 'attachment' in record
                    and equivalent(attachment_geometry(record['attachment']),attachment_geometry(attached[oid]))):
                matches.append((path,record,manifest['driver_pid']))
        except (OSError,KeyError,ValueError,TypeError):
            continue
    if not matches or any(pid==current['driver_pid'] for _,_,pid in matches):
        raise ValueError('target_attachment_current_or_unknown_owner')
    origin,record,pid=max(matches,key=lambda item:item[0].stat().st_mtime_ns)
    manager.records[oid]=deepcopy(record)
    manager.release_candidate(oid)
    try:
        manager.confirm_release(oid,obj,evidence_revision=revision,released=True,in_region=True)
    except RuntimeError:
        if manager.records[oid].get('state')!='RECONCILE_REQUIRED':raise
        manager.reconcile(oid)
    (manager.path.parent/'previous_trial_attachment_reconciliation.json').write_text(json.dumps({
        'previous_driver_pid':pid,'current_driver_pid':current['driver_pid'],
        'source_record':str(origin),'observation_receipt':stage['receipt'],
        'revision':revision,'observed_object':obj,
        'evidence':'Current snapshot-bound wrist target visibility and original RGB-D cube fit after confirmed new-driver observation initialization.',
        'arm_commands':0,'gripper_commands':0},indent=2))
    return True
