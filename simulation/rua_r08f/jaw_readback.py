"""F262. Grip position only until the independent comparison step."""
from pathlib import Path
import json,hashlib,sys,os,subprocess
from xml.etree.ElementTree import parse
from .episode_check import run_dir,check,lines
from .approach_review import sealed
from .ora_contracts import REV
from .upstream.ora import gripper_stall as gs


def upstream(root):
    test='tests/ora/environment/backends/libero_pro/test_libero_gripper_feedback.py'
    paths=[test,'ora/environment/controllers/gripper_stall.py',
           'ora/environment/backends/libero_pro/motion_settle.py',
           'ora/environment/backends/libero_pro/local_motion.py',
           'ora/environment/backends/robodojo/gripper_ramp.py']
    blobs={}
    for line in subprocess.check_output(['git','ls-tree','-r',REV,'--',*paths],cwd=root,text=True).splitlines():
        header,name=line.split('\t')
        blobs[name]=header.split()[-1]
        check(subprocess.check_output(['git','hash-object',name],cwd=root,text=True).strip()==blobs[name],name)
    check(len(blobs)==len(paths) and Path(gs.__file__).read_bytes()==(root/paths[1]).read_bytes(),'upstream')
    # Only the three independent measured-trace tests, with original imports.
    # Do not construct the hosted agent, receipt projections or any backend.
    source=(root/test).read_text().splitlines(keepends=True)
    portion=''.join(source[:12]+source[18:source.index(next(s for s in source if s.startswith('def _projected')))])
    out=Path(os.environ['R04_OUTPUT'])
    sample=out/'test_measured.py'
    with sample.open('x') as f:f.write(portion)
    runner="""import sys
sys.path.insert(0,sys.argv[1])
from ora.environment.backends.libero_pro.motion_settle import LIBERO_GRIPPER_STALL as rule
import pytest,json,dataclasses
print(json.dumps(dataclasses.asdict(rule)))
sys.exit(pytest.main(['-q','-p','no:cacheprovider',sys.argv[2]]))
"""
    interpreter=Path(os.environ['OPENARM_SIM_ROOT'])/'v10/benchmark/bin/python'
    p=subprocess.run([str(interpreter),'-B','-I','-c',runner,str(root),str(sample)],
              env=dict(PATH='/usr/bin:/bin',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',HOME=str(out),TMPDIR=str(out),
                       PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1'),
              cwd=out,capture_output=True,text=True,timeout=60)
    with (out/'measured-tests.log').open('x') as f:f.write(p.stdout+p.stderr)
    check(p.returncode==0 and '3 passed' in p.stdout,'measured tests')
    return dict(interpreter=str(interpreter),blobs=blobs,revision=REV,original_subset_sha256=hashlib.sha256(sample.read_bytes()).hexdigest(),
                suite=p.stdout.splitlines()[-1],parameters=json.loads(p.stdout.splitlines()[0]))


def evaluate(rule,tag):
    d=run_dir(tag)
    fixed=sealed(d,Path('rua_r08f')/tag[1:])
    model=parse(fixed('actual.xml'))
    span=0.
    for i in (1,2):
        name='gripper0_finger_joint'+str(i)
        limits=model.find(f".//joint[@name='{name}']").get('range')
        check(limits==model.find(f".//position[@joint='{name}']").get('ctrlrange'),'bounds')
        lo,hi=map(float,limits.split())
        span+=hi-lo
    packets={x['step']:x for x in lines(fixed('clock.jsonl')) if x['kind']=='sample'}
    ops=lines(fixed('control/audit.jsonl'))
    rows=[]
    for op in ops[1:]:
        if 'grip' not in op['cmd']:continue
        n,m=op['start'],op['end']
        check(n in packets,'initial jaw reading absent')
        end=m if op['receipt']['status']!='unknown' else min(m,max(packets))
        measured=[packets[i] for i in range(n,end+1)]
        check(all(abs(b['sim']-a['sim']-rule.tick_period_s)<1e-8 for a,b in zip(measured,measured[1:])),
              'control timing')
        trace=[abs(x['jaw'][0]-x['jaw'][1])/span for x in measured]
        target=float(op['cmd']['grip']==-1)
        stalls=[i for i in range(1,len(trace)) if gs.gripper_stalled(trace[:i+1],target=target,rule=rule)]
        # A stall signal is not a grasp. Compare to the actual independent
        # boundary only after computing with apertures and target alone.
        key=op['receipt']['execution']
        rows.append(dict(execution=key,steps=[n,m],measured_through=end,missing_ticks=m-end,opening=bool(target),span_m=span,
              measured_mm=[round(v*span*1000,5) for v in trace],
              early_stall_ticks=stalls,arrived=rule.arrived(trace[-1],target) if m==end else None,
              status=op['receipt']['status'],worker_only=op['receipt']['status']=='unknown'))
    return dict(run=d.name,measurements=rows)


def main(root):
    # Reuse the completed original upstream tests without running them again.
    if '--readback' in sys.argv:
        attempts=Path('runs/r08-jobs/R08OF262b')
        hashes={k:h for h,k in (row.split('  ',1) for row in
            Path('rua_r08f/F262b/originals.sha256').read_text().splitlines())}
        def fixed(name):
            file=attempts/name
            check(hashlib.sha256(file.read_bytes()).hexdigest()==hashes[str(file)],name)
            return file
        raw=fixed('measured-tests.log').read_text().splitlines()
        check('3 passed' in raw[-1] and
              Path(gs.__file__).read_bytes()==(root/'ora/environment/controllers/gripper_stall.py').read_bytes()
              and subprocess.check_output(['git','hash-object',gs.__file__],text=True).strip()==
              '371a82abbe0c791ae0ad63659d5236aa1ef88455','unverified controller')
        ref=dict(revision=REV,parameters=json.loads(raw[0]),suite=raw[-1],test_source='R08OF262b',
             original_subset_sha256=hashlib.sha256(fixed('test_measured.py').read_bytes()).hexdigest())
    else:
        ref=upstream(root)
    rule=gs.GripperStallRule(**ref['parameters'])
    return dict(reference=ref,measurements={k:evaluate(rule,k) for k in ('SF253','SF254','SF261')},
         scope='Original jaw encoder rule and public targets only. No grasp, load, release or stop attribution.')


if __name__=='__main__':print(json.dumps(main(Path(sys.argv[1]).resolve()),indent=2,allow_nan=False))
