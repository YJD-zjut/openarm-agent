"""Independent exact launcher routing checks; backend execution replaced explicitly."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch


def main(cache):
    ref='09d052f3993fc2a763bab5597f0fc386322d00bb'
    path='simulation/rua_r05/__main__.py'
    line=subprocess.check_output(['git','-C',cache,'ls-tree',ref,'--',path],text=True)
    expected=line.split()[2]
    raw=subprocess.check_output(['gh','api','repos/YJD-zjut/openarm-agent/contents/'+path+'?ref='+ref,
                                 '-H','Accept: application/vnd.github.raw+json'])
    assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==expected
    ns=dict(__name__='independent_fixed_launcher')
    exec(compile(raw,path,'exec'),ns)
    old={'panda':'rua_r05.run','panda-signal':'rua_r05.signal_trial',
         'panda-watch':'rua_r05.matched_watch','openarm':'rua_r05m.openarm_trial',
         'openarm-layout':'rua_r05m.new_task','openarm-multi':'rua_r05m.multi_task',
         'openarm-semantic':'rua_r05m.semantic_trial','openarm-body':'rua_r05.openarm_body_trial'}
    assert {k:ns['BACKENDS'][k]for k in old}==old
    assert set(ns['BACKENDS'])==set(old)|{'openarm-views','openarm-simple'}
    rows=[]
    for key,module in ns['BACKENDS'].items():
        args=['--example-value','not rewritten','--flag']
        assert ns['select']([key,'--',*args])==(module,args)
        previous=sys.argv
        called=[]

        def fake(name,*,run_name):
            called.append(dict(module=name,run_name=run_name,argv=list(sys.argv)))
        with patch.object(runpy,'run_module',side_effect=fake):ns['main']([key,'--',*args])
        assert sys.argv is previous
        assert called==[dict(module=module,run_name='__main__',argv=[module,*args])]
        rows.append(dict(backend=key,forwarded=called[0]))
    for key in ('openarm-views','openarm-simple'):
        previous=sys.argv
        with patch.object(runpy,'run_module',side_effect=RuntimeError('independent-backend-failure')):
            try:ns['main']([key,'--','--help'])
            except RuntimeError as e:assert str(e)=='independent-backend-failure'
            else:raise AssertionError('backend exception swallowed')
        assert sys.argv is previous
    for args in ([],['unknown-body']):
        with contextlib.redirect_stderr(io.StringIO()):
            try:ns['select'](args)
            except SystemExit as exc:assert exc.code==2
            else:raise AssertionError('unselected backend accepted')
    out=Path(os.environ['R04_OUTPUT'])
    (out/'source.py').write_bytes(raw)
    (out/'audit.json').write_text(json.dumps(dict(contributor='Monitor',fixed=ref,
        source_sha256=hashlib.sha256(raw).hexdigest(),source_git_blob=expected,
        routing=rows,old_eight_mappings_preserved=True,backend_exception_and_argv_restoration=True,
        missing_and_unknown_selection_rejected=True,model_calls=0,physics_steps=0,
        scope='Exact real launcher parser/main code with explicitly mocked runpy backend dispatch. '
              'No backend import/help/runtime/native simulation, uniform API equivalence, strategy transfer '
              'or autonomous benefit claim. Only routing, parameter preservation and exception/restoration semantics.'),indent=2))
    print('ten exact routing cases and exception/selection boundaries verified; no backend run')


if __name__=='__main__':main(sys.argv[1])
