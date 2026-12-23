"""Read-only provider preflight; no model service or simulation constructed."""
import hashlib,json,os
from pathlib import Path
from rua_r05m.archive_reader import ArchiveReader

def main(root):
    root=Path(root);before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in root.iterdir() if p.is_file()};p=ArchiveReader(root)
    original_api={t['function']['name']:t for t in json.loads((root/'0.request.json').read_text())['tools']}
    assert all(t==original_api[t['function']['name']] for t in p.tools)
    state=(p.sim.d.time,len(p.sim.ops),p.sim.snap,set(p.sim.cameras_by_id))
    catalog,images=p.call('snapshot_catalog',{});assert catalog['frames'] and not images
    result,images=p.call('observation_window',dict(start_s=1,end_s=5,source_kind='all',include_images=True));assert len(result['frames'])==2 and len(images)==4
    denied,images=p.call('execute_robot_action',{'gripper_command':'close'});assert denied['error']=='archive_read_only_tool_unavailable' and not images
    bad,_=p.call('review_snapshot',dict(snapshot_id='other-run',camera='d415'));assert bad['error']=='unknown_or_inconsistent_snapshot'
    assert state==(p.sim.d.time,len(p.sim.ops),p.sim.snap,set(p.sim.cameras_by_id))
    assert before=={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in root.iterdir() if f.is_file()}
    out=dict(contributor='Monitor',archive_run=root.name,source_files_sha256=before,offered_tools=[t['function']['name'] for t in p.tools],existing_interval_frames=2,image_parts=4,unadvertised_write_refused=True,cross_run_refused=True,archive_and_provider_state_unchanged=True,model_calls=0,physical_integrations=0,scope='Preflight only, not autonomous evidence acquisition or model success; no original-world/Agent resumption.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('archive-only provider and original preservation passed')

if __name__=='__main__':
    import sys
    main(sys.argv[1])
