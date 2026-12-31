"""CPU binding for the repository CLIPSeg helper. A model supplies only stdin."""
from hashlib import sha256
import os
from pathlib import Path
import subprocess

SOURCE=Path(__file__).resolve().parents[2]/'integrations/codex_openarm_mcp/perception_worker/clipseg.py'


def predict(wire):
    root=Path(os.environ['OPENARM_SIM_ROOT']).resolve()/'v10'
    env=dict(os.environ,PYTHONPATH=str(root/'torchlib'),CUDA_VISIBLE_DEVICES='',
             HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',OMP_NUM_THREADS='3')
    env.pop('LD_PRELOAD',None)
    # Explicit Python executable and immutable source. No hostname or shell.
    exe=root/'cpu/bin/python'
    script=Path(__file__).resolve()
    out=subprocess.run([str(exe),'-Bs',str(script)],input=wire,capture_output=True,env=env)
    return out,sha256(script.read_bytes()+SOURCE.read_bytes()).hexdigest()


def worker():
    # Same fixed algorithm, format and weight check. Python 3.10 predates
    # hashlib.file_digest. Keep the original source and all shared settings intact.
    src=SOURCE.read_bytes()
    if sha256(src).hexdigest()!='fc01be01489073445372cbe99f988b88bad99b87a927a888c48a7577d2e857fa':
        raise ValueError('review CLIPSeg binding after upstream change')
    text=src.decode().replace("Path.home()/'rua-perception/clipseg'",
                              "Path(os.environ['OPENARM_SIM_ROOT'])/'v10/clip'")
    text=text.replace("hashlib.file_digest(stream,'sha256')","digest(stream)")
    def digest(stream):
        h=sha256()
        for b in iter(lambda:stream.read(1048576),b''):
            h.update(b)
        return h
    ns=dict(__name__='isolated_cpu_clip',digest=digest)
    exec(compile(text,str(SOURCE),'exec'),ns)
    ns['main']()


if __name__=='__main__':
    worker()
