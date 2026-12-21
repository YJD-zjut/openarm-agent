import os,json,signal,sys,datetime
from pathlib import Path
for i in sys.argv[1:]:
 p=Path('experiments-lite/R04M-SVC17G'+i)
 pid=int((p/'pid').read_text())
 args=Path(f'/proc/{pid}/cmdline').read_bytes().decode().split('\0')
 assert str(p.resolve()) in args and 'tmp/inference_bridge.py' in args and str(18440+int(i)) in args
 w={f.stem for f in p.glob('*.wire')}; r={f.stem for f in p.glob('*.response')}
 assert w==r and len(w)>0
 with (p/'monitor_stop.json').open('x') as f: json.dump(dict(time=datetime.datetime.now(datetime.timezone.utc).isoformat(),reason='Respective isolated client terminal; all bridge requests returned.',pid=pid,pairs=len(w),pending=[]),f)
 os.kill(pid,signal.SIGTERM);print(i,pid,len(w))
