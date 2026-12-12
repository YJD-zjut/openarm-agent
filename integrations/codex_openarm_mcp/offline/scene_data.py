"""Load camera-only samples or hashed V2 evidence. Never relabel replay as live."""
import json
import zlib
from pathlib import Path
import numpy as np
from openarm_mcp.task_evidence import load, sha, BASE


def capture(root):
    frames = {}
    for c in ('d415','d435'):
        meta = json.loads((root/(c+'.json')).read_text())
        frames[c] = dict(camera_name=c, valid=True, source='camera_only', revision=c+':'+str(meta['received_unix_ns']),
            image_bytes=(root/(c+'.png')).read_bytes(), depth_bytes=np.load(root/(c+'.npy')).tobytes(),
            components=dict(image={'camera_serial':meta['camera_serial']},rgbd_metadata=meta))
    return dict(snapshot_id='camera_'+str(frames['d415']['components']['rgbd_metadata']['received_unix_ns']), frames=frames)


def replay(sid):
    root = BASE/sid
    snap,root = load(dict(directory=str(root),snapshot_id=sid,manifest_sha256=sha(root/'manifest.json')))
    for c,f in snap['frames'].items():
        f.update(source='historical_capture',image_bytes=(root/(c+'.rgb.jpg')).read_bytes(),
                 depth_bytes=zlib.decompress((root/(c+'.depth.f32.zlib')).read_bytes()))
    return snap
