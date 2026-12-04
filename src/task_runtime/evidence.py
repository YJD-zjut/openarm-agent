"""Current evidence and raw artifacts. Historical geometry remains explicit."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from uuid import uuid4


class DualRGBDObserver:
    """Use existing ObservationClient validation/transport; no action interfaces.

robot_reader and scene_reader are read-only injected providers. A frame becoming
occluded does not overwrite a retained object pose with an invented new pose.
"""
    def __init__(self, directory, clients, *, robot_reader=None, scene_reader=None):
        self.directory = Path(directory); self.directory.mkdir(parents=True,exist_ok=True)
        self.clients = clients
        self.robot_reader, self.scene_reader = robot_reader, scene_reader

    def capture(self, *, after=None, camera=None):
        token = uuid4().hex; out = self.directory/token; out.mkdir()
        observation = {'revision':token,'after_request':after,'available':True,
                       'frames':{},'robot':{},'object_updates':{},'source':'live_RGBD'}
        requested = {'observe_global':'d415','observe_local':'d435'}.get(camera)
        # Keep both views even when one is the focus. No extra Agent call.
        for name, client in self.clients.items():
            try:
                snap = client.observe(timeout=8.)
                jpeg = snap.images[name]; depth = snap.depth_images[name]
                (out/(name+'.jpg')).write_bytes(jpeg); (out/(name+'.depth_f32le')).write_bytes(depth)
                meta = {'revision':snap.revision,'captured_at':snap.captured_at.isoformat(),
                        'robot_state':snap.robot_state,'tcp_fk':snap.tcp_fk,
                        'image':str(out/(name+'.jpg')),'depth':str(out/(name+'.depth_f32le')),
                        'image_sha256':hashlib.sha256(jpeg).hexdigest(),
                        'depth_sha256':hashlib.sha256(depth).hexdigest()}
                (out/(name+'.json')).write_text(json.dumps(meta,indent=2))
                observation['frames'][name] = meta
            except Exception as exc:
                observation['frames'][name] = {'available':False,'error':str(exc)}
        if self.robot_reader is not None: observation['robot'] = self.robot_reader()
        if self.scene_reader is not None: observation['scene'] = self.scene_reader()
        observation['focus_camera'] = requested
        observation['available'] = any('image' in f for f in observation['frames'].values())
        (out/'observation.json').write_text(json.dumps(observation,indent=2))
        return observation


class ArchivedRGBDObserver(DualRGBDObserver):
    """File replay goes through the SAME existing RGB-D decoder, never HTTP."""
    def __init__(self, directory, folders, *, robot_reader=None, scene_reader=None):
        self.folders = list(map(Path,folders)); self.index = 0
        super().__init__(directory,{},robot_reader=robot_reader,scene_reader=scene_reader)

    def capture(self, *, after=None, camera=None):
        from openarm_agent.observation_client import ObservationClient
        folder = self.folders[min(self.index,len(self.folders)-1)]; self.index += 1
        class FileClient:
            def __init__(self,name): self.name=name
            def observe(self,*,timeout):
                import base64,zlib,numpy as np
                payload=json.loads((folder/(self.name+'.json')).read_text())
                # Sealed captures keep JPEG/depth in sidecars rather than JSON.
                payload['image']['data_base64']=base64.b64encode((folder/(self.name+'.jpg')).read_bytes()).decode('ascii')
                raw=np.asarray(np.load(folder/(self.name+'_depth.npy')),dtype='<f4').tobytes()
                payload['depth_m_f32le_zlib_base64']=base64.b64encode(zlib.compress(raw)).decode('ascii')
                return ObservationClient(camera=self.name,rgbd=True)._snapshot(payload)
        self.clients = {c:FileClient(c) for c in ('d415','d435')}
        result = super().capture(after=after,camera=camera)
        result.update(source='archived_RGBD_NOT_live',source_directory=str(folder))
        return result
