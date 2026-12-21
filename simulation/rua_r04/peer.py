"""R04-I00 independent negative controls on Scientist's pinned C1; no control."""
import sys,json,os,hashlib,unittest
from pathlib import Path
from rua_r04.panda import sample
root=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-sources'/'3aaa3db'
for p in sorted(root.glob('*.py')):print(p.name,hashlib.sha256(p.read_bytes()).hexdigest())
sys.path.insert(0,str(root))
import r04_event as c
import r04_event_test
suite=unittest.defaultTestLoader.loadTestsFromModule(r04_event_test)
assert unittest.TextTestRunner().run(suite).wasSuccessful()
p=Path('r02_h_review/11871ad4ee2f47ea957915665a716703')
e=next(sample(p))
r=c.tap(p/'tap.npz',p.name)
assert (r['run'],r['body'],r['capture_ns'],r['state']['eef'],r['sim_s'],r['evidence'])==(e['run'],e['body_id'],e['captured_ns'],e['tcp_m'],e['time_s'],'sha256:'+e['packet_sha256'])
pending=dict(r,capture_ns=r['capture_ns']-100,status='pending',depends=['motion','target'])
for change,expected in [('unknown','unknown'),('stable','consistent'),('changed','reconsider')]:
    assert c.review(pending,r,dict(target=change,motion='stable'))==expected
for change in (dict(body='OpenArm'),dict(evidence=''),dict(capture_ns=r['capture_ns']-200)):
    print(change,c.review(pending,dict(r,**change),{'target':'changed'}))
print('synthetic malformed clock',c.review(pending,dict(r,capture_ns=float('nan')),{'target':'changed'}))
print('identical evidence and newer timestamp',c.review(pending,r,{'target':'changed'}))
