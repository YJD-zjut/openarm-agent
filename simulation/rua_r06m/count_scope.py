"""Static inventory, not a discovery or a pass count. No test imports."""
from collections import Counter
from pathlib import Path
import ast,json,os,subprocess
REV='674303c34006cce47d81273b998777b9062fc254'
def git(*args):
    return subprocess.check_output(['git',*args])
out=Path(os.environ['R04_OUTPUT'])
result={}
for suite in ('rua_r05','rua_r06'):
    files={}
    for line in git('ls-tree','-r',REV,suite).decode().splitlines():
        _,_,oid,name=line.split()
        if not Path(name).match('test_*.py'):continue
        tree=ast.parse(git('cat-file','blob',oid))
        classes={}
        for c in tree.body:
            if isinstance(c,ast.ClassDef):
                methods=[m.name for m in c.body if isinstance(m,(ast.FunctionDef,ast.AsyncFunctionDef)) and m.name.startswith('test')]
                if methods:classes[c.name]=dict(bases=[ast.unparse(b) for b in c.bases],methods=methods)
        files[name]=dict(blob=oid,classes=classes,load_tests=any(getattr(n,'name',None)=='load_tests' for n in tree.body))
    cls=[c for v in files.values() for c in v['classes'].values()]
    print(suite,len(files),len(cls),sum(len(c['methods']) for c in cls),Counter(b for c in cls for b in c['bases']),sum(v['load_tests'] for v in files.values()))
    result[suite]=files
(out/'result.json').write_text(json.dumps(dict(revision=REV,static_only=result),indent=2))
