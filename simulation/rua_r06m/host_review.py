"""One registered independent lifecycle on the laptop and existing school host."""
import os,json,subprocess,sys,time
from pathlib import Path
from rua_r06m import simple_service_start as start, simple_service_preflight as check

out=Path(os.environ['R04_OUTPUT'])
ssh=['ssh','-T','-o','BatchMode=yes','-o','RemoteCommand=none','-o','ConnectTimeout=15']
remote='/data/vla/YJD_rua/experiments-lite/R05M-M03-S36'
def server(cmd):
    return subprocess.check_output([*ssh,'evorua',cmd],text=True)
def main():
    assert out.name=='M05-R06LIVE1'
    assert not server('test ! -e '+remote)
    print(server('nvidia-smi --query-gpu=index,memory.free --format=csv'),flush=True)
    start.main('M03-S36',mode='delta512')
    while True:
        status=server("python3 - <<'END'\nfrom pathlib import Path\nimport urllib.request,json\np=Path('"+remote+"')\nif (p/'exit').exists():print('failed')\nelse:\n try:\n  h=json.load(urllib.request.urlopen('http://127.0.0.1:19040/',timeout=5))\n  print('ready' if h.get('worker',{}).get('ready') else 'starting')\n except Exception:print('starting')\nEND").strip()
        if status=='ready':break
        if status!='starting':raise RuntimeError(status)
        time.sleep(3)
    check.main('M03-S36')
    cfg=json.loads((out/'services.json').read_bytes())
    assert len(cfg)==1 and cfg[0]['tag']=='R05M-M03-S36'
    tunnel=subprocess.Popen([*ssh,'-o','ExitOnForwardFailure=yes','-N','-L','127.0.0.1:19157:127.0.0.1:19040','evorua'])
    try:
        import urllib.request
        while tunnel.poll() is None:
            try:
                with urllib.request.urlopen('http://127.0.0.1:19157/',timeout=5) as f:
                    assert json.load(f)['deployment']==cfg[0]['deployment']
                break
            except OSError:time.sleep(.5)
        assert tunnel.poll() is None
        subprocess.run([sys.executable,'-m','rua_r06m.live_review'],check=True)
        r=out/'review'
        reply=json.loads((r/'response.json').read_bytes())
        assert reply['delivery']=='reply_received'
        rid=reply['client_request_id']
        assert len(rid)==32 and rid.isalnum()
        subprocess.run(['rsync','-a','-e','ssh -T -o BatchMode=yes -o RemoteCommand=none','evorua:'+remote+'/service/',str(out/'server')+'/'],check=True)
        load=lambda p:json.loads(p.read_bytes())
        assert load(out/'server'/(rid+'.wire.json'))==dict(load(r/'wire.json'),client_request_id=rid)
        assert load(out/'server'/(rid+'.response.json'))=={k:v for k,v in reply.items() if k!='delivery'}
        assert len(list((out/'server').glob('*.wire.json')))==1
        script=(out.parent/'M05-R06POST1/release.py').read_text().replace('R06E01','R06LIVE1').replace('S35','S36')
        script=script.replace('config=json.loads(sys.stdin.readline());run=json.loads(sys.stdin.readline())','config='+repr(cfg)+';run=None')
        receipt=subprocess.check_output([*ssh,'evorua','python3 -'],input=script.encode())
        (out/'release.json').write_bytes(receipt)
        print('released',receipt,flush=True)
    finally:
        tunnel.terminate()
        tunnel.wait()
if __name__=='__main__':main()
