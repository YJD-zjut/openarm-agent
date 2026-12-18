"""Standalone -I -S subprocess. Only JSON values, no imports or object access in user code."""
import ast, json, sys, resource, math

def send(**msg):
    line=json.dumps(msg,allow_nan=False)
    if len(line)>65536:raise ValueError('output too large')
    print(line,flush=True)

def call(name,**kw):
    send(call=name,args=kw)
    return json.loads(input())

def run():
    resource.setrlimit(resource.RLIMIT_CPU,(2,2))
    resource.setrlimit(resource.RLIMIT_AS,(96<<20,96<<20))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    data=json.loads(input())
    tree=ast.parse(data['code'])
    allowed=(ast.Module,ast.Assign,ast.Expr,ast.Name,ast.Load,ast.Store,ast.Constant,ast.List,
        ast.Tuple,ast.Dict,ast.Subscript,ast.Slice,ast.Call,ast.keyword,ast.If,ast.IfExp,
        ast.ListComp,ast.comprehension,ast.For,ast.Break,ast.Continue,ast.BinOp,ast.UnaryOp,ast.BoolOp,ast.Compare,
        ast.Add,ast.Sub,ast.Mult,ast.Div,ast.FloorDiv,ast.USub,ast.UAdd,ast.Not,
        ast.And,ast.Or,ast.Lt,ast.Gt,ast.LtE,ast.GtE,ast.Eq,ast.NotEq,ast.In,ast.NotIn,ast.Is,ast.IsNot)
    funcs=dict(call=call,range=range,abs=abs,min=min,max=max,sum=sum,len=len,round=round,
               sqrt=math.sqrt,sin=math.sin,cos=math.cos,atan2=math.atan2)
    for node in ast.walk(tree):
        if type(node) not in allowed:raise ValueError(type(node).__name__)
        if isinstance(node,ast.Name) and node.id.startswith('_'):raise ValueError('private')
        if isinstance(node,ast.Call) and (not isinstance(node.func,ast.Name) or node.func.id not in funcs):
            raise ValueError('unsupported function')
        if isinstance(node,ast.Name) and isinstance(node.ctx,ast.Store) and node.id in funcs:
            raise ValueError('reserved')
    env={'__builtins__':{},**funcs,'saved':data['saved'],'result':None}
    exec(compile(tree,'workspace','exec'),env)
    send(result=env['result'])
if __name__=='__main__':
    try:run()
    except Exception as e:send(error=type(e).__name__+': '+str(e)[:180])
