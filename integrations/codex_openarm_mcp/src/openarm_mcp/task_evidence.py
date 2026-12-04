"""Immutable selected-snapshot artifacts; references, not a task engine/database."""
import hashlib,json,zlib
from threading import RLock
_LOCK=RLock()
from pathlib import Path
from .snapshot_store import public_snapshot
from .errors import AdapterError
ROOT=Path(__file__).resolve().parents[4]
BASE=ROOT/'integrations/codex_openarm_mcp/runtime/evidence'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def persist(snapshot):
    with _LOCK:
        return _persist(snapshot)


def _persist(snapshot):
    sid=snapshot['snapshot_id']
    import re
    if not re.fullmatch(r'[0-9a-f]{32}',sid):raise AdapterError('invalid_snapshot_id','Invalid evidence identity.')
    folder=BASE/sid
    if (folder/'manifest.json').exists():return {'snapshot_id':sid,'directory':str(folder),'manifest_sha256':sha(folder/'manifest.json')}
    folder.mkdir(parents=True,exist_ok=True);files={}
    for camera,frame in snapshot['frames'].items():
        if camera not in ('d415','d435'):raise AdapterError('invalid_camera','Unexpected evidence camera.')
        for kind,key in [('rgb.jpg','image_bytes'),('depth.f32.zlib','depth_bytes')]:
            raw=frame.get(key)
            if raw:
                path=folder/(camera+'.'+kind);path.write_bytes(zlib.compress(raw) if key=='depth_bytes' else raw);files[path.name]=sha(path)
    path=folder/'snapshot.json';path.write_text(json.dumps(public_snapshot(snapshot),indent=2));files[path.name]=sha(path)
    (folder/'manifest.json').write_text(json.dumps({'source':'captured_robot_bridge_snapshot','snapshot_id':sid,'files':files},indent=2))
    return {'snapshot_id':sid,'directory':str(folder),'manifest_sha256':sha(folder/'manifest.json')}


def load(reference):
    folder=Path(reference['directory']).resolve()
    if folder.parent!=BASE.resolve() or folder.name!=reference['snapshot_id'] or sha(folder/'manifest.json')!=reference['manifest_sha256']:
        raise ValueError('evidence_reference_mismatch')
    manifest=json.loads((folder/'manifest.json').read_text())
    for name,digest in manifest['files'].items():
        path=folder/name
        if path.is_symlink() or path.parent!=folder or sha(path)!=digest:raise ValueError('evidence_artifact_changed')
    return json.loads((folder/'snapshot.json').read_text()),folder


def bind(directory,reference,preview=None):
    """Before claim only. No duplicate RGB-D, no executable result fabrication."""
    directory=Path(directory)
    if (directory/'mcp_execution_claim.json').exists():raise ValueError('claimed_bundle_not_mutable')
    snapshot,folder=load(reference);manifest=json.loads((directory/'bundle.json').read_text())
    stamps=[f.get('components',{}).get('image',{}).get('received_unix_ns') for f in snapshot['frames'].values()]
    stamps=[stamp for stamp in stamps if type(stamp) is int and stamp>0]
    depth_available={c:(folder/(c+'.depth.f32.zlib')).exists() for c in snapshot['frames']}
    images=[{'camera_name':c,'path':str(folder/(c+'.rgb.jpg')),'sha256':sha(folder/(c+'.rgb.jpg')),
             'revision':f['revision']} for c,f in snapshot['frames'].items() if (folder/(c+'.rgb.jpg')).exists()]
    data={'source':'recorded_current_task_observation','replay':False,'driver_pid':manifest['driver_pid'],
          'task':manifest.get('task'),'revision':manifest['revision'],'capture_received_unix_ns':max(stamps,default=None),
          'frame_metadata':snapshot['frames'],'image_files':images,'snapshot_reference':reference,
          'geometry':preview.get('geometry_evidence',{}) if preview else {},
          'geometry_provenance':preview.get('provenance',{}) if preview else {},
          'raw_historical_depth_arrays_available':any(depth_available.values()),
          'raw_depth_available_by_camera':depth_available,
          'geometry_snapshot_id':preview.get('snapshot_id') if preview else None,
          'geometry_revision':preview.get('revision') if preview else None,
          'geometry_is_same_snapshot':preview.get('snapshot_id')==snapshot['snapshot_id'] if preview else None,
          'limitation':'Earlier same-task observation. Stationarity and contact are not asserted; execution requires current feedback and original guards.'}
    if preview:
        manifest['task_geometry']={'snapshot_reference':reference,'preview':{k:v for k,v in preview.items() if k!='candidates'}}
    path=directory/'decision_evidence_reference.json';path.write_text(json.dumps(data,indent=2));manifest['sha256']['decision_evidence_reference']=sha(path)
    (directory/'bundle.json').write_text(json.dumps(manifest,indent=2))
