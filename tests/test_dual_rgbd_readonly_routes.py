"""HTTP contract checks; camera/state doubles, no ROS or hardware initialization."""
import importlib.util,json,threading,unittest
from pathlib import Path
from http.server import HTTPServer
from urllib.request import urlopen
from urllib.error import HTTPError
import numpy as np
spec=importlib.util.spec_from_file_location('readonly_bridge_routes',Path(__file__).parents[1]/'scripts/run_readonly_robot_bridge.py');bridge=importlib.util.module_from_spec(spec);spec.loader.exec_module(bridge)
class Camera:
 grounded=True
 def __init__(self,serial):self.serial=serial
 def fresh_frame(self):return (0,123,1.,'timestamp_domain.global_time',np.zeros((2,3,3),np.uint8),np.ones((2,3),np.float32),{'received_unix_ns':123})
class State:
 def joint_at(self,ns):return {'stamp_ns':1000000,'name':['test'],'position':[0.]}
class Routes(unittest.TestCase):
 def request(self,path,global_camera=True):
  server=HTTPServer(('127.0.0.1',0),bridge.make_handler(State(),Camera('wrist'),Camera('chest') if global_camera else None))
  worker=threading.Thread(target=server.handle_request);worker.start()
  try:
   try:
    with urlopen(f'http://127.0.0.1:{server.server_port}'+path) as f:return f.status,json.load(f)
   except HTTPError as e:return e.code,json.load(e)
  finally:worker.join(timeout=2);server.server_close()
 def test_local_contract_retained(self):
  status,r=self.request('/observation/local_rgbd');self.assertEqual(status,200);self.assertEqual(r['image']['camera_serial'],'wrist');self.assertEqual(r['image']['role'],'wrist');self.assertEqual(r['revision'],'local:123:1000000')
 def test_global_camera_and_revision(self):
  status,r=self.request('/observation/global_rgbd');self.assertEqual(status,200);self.assertEqual(r['image']['camera_serial'],'chest');self.assertEqual(r['image']['role'],'global');self.assertEqual(r['revision'],'global:123:1000000')
 def test_global_missing_rejects(self):self.assertEqual(self.request('/observation/global_rgbd',False)[0],503)
 def test_query_rejects(self):self.assertEqual(self.request('/observation/global_rgbd?fake=1')[0],503)
if __name__=='__main__':unittest.main()
