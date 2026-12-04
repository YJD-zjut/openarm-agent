"""External capture/read services for one reviewed short-Y cycle."""
import json,os,signal,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PAIRED={'y5_forward_hold','y5_return_hold'}

class PhaseSchedule:
    def __init__(self):self.phase=None;self.started=0.;self.launched=set()
    def update(self,label,now,running=False):
        if label!=self.phase:
            if running:raise RuntimeError('Read still running at phase boundary')
            self.phase=label;self.started=now
        if label in PAIRED and now-self.started>=12 and label not in self.launched:
            self.launched.add(label);return True
        return False

class Services:
    def __init__(self,plan,output,pid):
        self.plan=plan;self.output=output;self.pid=pid;self.schedule=PhaseSchedule();self.child=None
        self.camera=None;self.camera_dir=output/'D415';self.reads=[]
    def start_camera(self):
        self.camera=subprocess.Popen([sys.executable,str(ROOT/'scripts/record_fixed_D415_H5_diagnostic.py'),'--output',str(self.camera_dir),'--seconds','140','--width','1280','--height','720'],start_new_session=True)
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            if self.camera.poll() is not None:raise RuntimeError('Camera exited before readiness')
            p=self.camera_dir/'frames.jsonl'
            if p.exists() and len(p.read_text().splitlines())>=20:return
            time.sleep(.1)
        raise RuntimeError('Camera readiness timeout')
    def camera_fresh(self):
        if self.camera.poll() is not None:raise RuntimeError('Camera exited')
        with (self.camera_dir/'frames.jsonl').open('rb') as f:
            f.seek(0,2);size=f.tell();f.seek(max(0,size-4096));lines=f.read().splitlines()
        rows=[]
        for line in lines:
            try:rows.append(json.loads(line))
            except (ValueError,UnicodeError):pass
        if not rows or time.monotonic()-rows[-1]['host_monotonic']>.5:raise RuntimeError('Camera recording stale')
    def tick(self,label):
        self.camera_fresh()
        if self.child and self.child.poll() is not None:
            if self.child.returncode:raise RuntimeError('Finite encoder read failed')
            for name in ('reader_outcome.json','observer_outcome.json'):
                r=json.loads((self.reads[-1]/name).read_text())
                if not r['completed'] or r.get('fault'):raise RuntimeError('Encoder read incomplete')
            self.child=None
        if self.schedule.update(label,time.monotonic(),self.child is not None):
            directory=self.output/label
            self.child=subprocess.Popen([sys.executable,str(ROOT/'scripts/encoder_static_handshake_v2.py'),'--execute','--manifest',self.plan['deployment_manifest'],'--pid',str(self.pid),'--output-dir',str(directory)],start_new_session=True)
            self.reads.append(directory)
    def finish(self):
        if self.child or self.schedule.launched!=PAIRED:raise RuntimeError('Paired reads incomplete')
    def close(self):
        for process in (self.child,self.camera):
            if process and process.poll() is None:
                os.killpg(process.pid,signal.SIGTERM)
                try:process.wait(timeout=2)
                except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait()
