import ast,json,time,subprocess,select,sys
from pathlib import Path
src=Path('r03c.py');fn=next(n for n in ast.parse(src.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='program')
ns=dict(subprocess=subprocess,sys=sys,Path=Path,json=json,select=select,time=time)
exec(compile(ast.Module(body=[fn],type_ignores=[]),str(src),'exec'),ns)
out=[]
for turn in (3,7,14):
 response=json.loads(Path(f'r03c_data/C14-P/{turn}.response').read_text());args=json.loads(response['choices'][0]['message']['tool_calls'][0]['function']['arguments']);calls=[]
 def dispatch(name,args):calls.append(dict(name=name,args=args));return dict(status='read')
 result=ns['program'](args['code'],{},dispatch,time.monotonic()+5)
 out.append(dict(turn=turn,model_program=args,dispatches=calls,result=result))
print(json.dumps(out,indent=2))
