"""Standalone -I -S subprocess. Only JSON values, no imports or object access in user code."""
import ast, json, sys, resource, math

CPU,MIB,CHARS=(map(int,sys.argv[1:]) if __name__=='__main__' and len(sys.argv)==4 else (2,96,65536))

def send(**msg):
    line=json.dumps(msg,allow_nan=False)
    if len(line)>CHARS:raise ValueError('output too large')
    print(line,flush=True)

def call(name,**kw):
    send(call=name,args=kw)
    return json.loads(input())

class DataMethods(ast.NodeTransformer):
    # Only direct calls on exact built-in JSON containers. No method references.
    def visit_Call(self,node):
        self.generic_visit(node)
        if isinstance(node.func,ast.Attribute) and node.func.attr in ('get','append'):
            node.args.insert(0,node.func.value)
            node.func=ast.Name(id='_'+node.func.attr,ctx=ast.Load())
        return node

def scalar_text(value):
    if type(value) not in (int, float, str, bool, type(None)):
        raise ValueError('str expects a JSON scalar')
    return str(value)

def validate(code):
    tree=ast.parse(code)
    if any(isinstance(n,ast.Name) and n.id.startswith('_') for n in ast.walk(tree)):raise ValueError('private')
    tree=ast.fix_missing_locations(DataMethods().visit(tree))
    allowed=(ast.Module,ast.Assign,ast.Expr,ast.Name,ast.Load,ast.Store,ast.Constant,ast.List,
        ast.Tuple,ast.Dict,ast.Subscript,ast.Slice,ast.Call,ast.keyword,ast.If,ast.IfExp,
        ast.GeneratorExp,ast.ListComp,ast.comprehension,ast.For,ast.Break,ast.Continue,ast.BinOp,ast.UnaryOp,ast.BoolOp,ast.Compare,
        ast.Add,ast.Sub,ast.Mult,ast.Div,ast.FloorDiv,ast.USub,ast.UAdd,ast.Not,
        ast.And,ast.Or,ast.Lt,ast.Gt,ast.LtE,ast.GtE,ast.Eq,ast.NotEq,ast.In,ast.NotIn,ast.Is,ast.IsNot)
    funcs=dict(str=scalar_text,_get=dict.get,_append=list.append,call=call,range=range,abs=abs,min=min,max=max,sum=sum,len=len,round=round,
               sqrt=math.sqrt,sin=math.sin,cos=math.cos,atan2=math.atan2)
    for node in ast.walk(tree):
        if type(node) not in allowed:raise ValueError(type(node).__name__)
        if isinstance(node,ast.Call) and (not isinstance(node.func,ast.Name) or node.func.id not in funcs):
            raise ValueError('unsupported function: '+getattr(node.func,'id','indirect call')[:60])
        if isinstance(node,ast.Name) and isinstance(node.ctx,ast.Store) and node.id in funcs:
            raise ValueError('reserved')
    return tree,funcs


class SessionSaved(dict):
    # Track an explicit overwrite even when the replacement is equal.
    def __init__(self,seed):
        super().__init__(seed)
        self.written=set()

    def __setitem__(self,k,v):
        self.written.add(k)
        super().__setitem__(k,v)


def portable(value):
    # No references to a worker, functions, tuples converted to lists,
    # ambiguous object keys, NaNs, or cyclic data in a persistent variable.
    if isinstance(value,dict):
        return all(type(k) is str and portable(v) for k,v in value.items())
    if type(value) is list:return all(portable(v) for v in value)
    return type(value) in (str,int,bool,type(None)) or (type(value) is float and math.isfinite(value))


def session_changes(env,funcs,saved,before):
    if env['saved'] is not saved:raise ValueError('saved is the session mapping')
    changes=dict(saved={},variables={},not_persisted=[])
    # Object order and JSON type are observable. A nested list may have
    # been edited via an alias without assigning to the top-level key.
    for name,value in saved.items():
        if type(name) is not str or not portable(value):
            raise ValueError('saved entries require string keys and finite JSON values')
        if name in saved.written or json.dumps(value,allow_nan=False)!=before['saved'][name]:
            changes['saved'][name]=value
    for name,value in env.items():
        if name.startswith('_') or name in funcs or name in ('saved','result'):continue
        try:usable=value is not saved and portable(value)
        except RecursionError:usable=False
        if not usable:
            changes['not_persisted'].append(name)
        elif json.dumps(value,allow_nan=False)!=before['variables'].get(name):
            changes['variables'][name]=value
    return changes


def run():
    resource.setrlimit(resource.RLIMIT_CPU,(CPU,CPU))
    resource.setrlimit(resource.RLIMIT_AS,(MIB<<20,MIB<<20))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    data=json.loads(input())
    if 'validate_cell' in data:
        # This process has no access to an actuator. Validate the whole cell,
        # including its yet-to-run suffix, *before* the caller grants any RPC.
        tree,_=validate(data['validate_cell'])
        compile(tree,'workspace','exec')
        bodies=[]
        for src in data['chunks']:
            part,_=validate(src)
            compile(part,'workspace','exec')
            bodies.extend(part.body)
        send(equivalent=ast.dump(tree)==ast.dump(ast.Module(body=bodies,type_ignores=[])))
        return
    _,funcs=validate('')
    env={'__builtins__':{},**funcs,'saved':data['saved'],'result':None}
    persistent='cell_variables' in data
    if persistent:
        variables=data['cell_variables']
        if any(not k.isidentifier() or k.startswith('_') or k in env for k in variables):
            raise ValueError('reserved session variable')
        before={k:{n:json.dumps(v,allow_nan=False) for n,v in seed.items()}
                for k,seed in (('saved',data['saved']),('variables',variables))}
        saved=SessionSaved(data['saved'])
        env.update(variables,saved=saved)
        # Persistent variables remain readable. Only this cell's executed
        # module-level bindings can claim the result or legacy out alias.
        # A stale value, an untaken branch or a comprehension target cannot.
        env=SessionSaved(env)
    assigned=False
    stream=data.get('stream') is True
    while True:
        part=json.loads(input()) if stream else data
        if stream and 'seal' in part:break
        tree,_=validate(part['code'])
        if persistent and any(isinstance(n,ast.Name) and n.id=='saved' and
                              isinstance(n.ctx,ast.Store) for n in ast.walk(tree)):
            raise ValueError('assign saved[key], not the mapping')
        assigned |= any(isinstance(n,ast.Name) and n.id=='result' and isinstance(n.ctx,ast.Store)
                        for n in ast.walk(tree))
        if data.get('echo_value') and tree.body:
            # PyRUA-Lean-style trailing value (see rua_r08f/upstream).
            # Compile one assignment *instead* of the original Expr. The
            # reserved slot is never accessible to agent code. Never rerun
            # an expression: it may perform a real action or mutate a list.
            env.pop('_echo',None)
            last=tree.body[-1]
            if isinstance(last,ast.Expr):
                tree.body[-1]=ast.copy_location(ast.Assign(
                    targets=[ast.Name(id='_echo',ctx=ast.Store())],value=last.value),last)
                ast.fix_missing_locations(tree)
        exec(compile(tree,'workspace','exec'),env)
        if not stream:break
        send(ready=True)
    if persistent:assigned='result' in env.written
    output_bound='out' in (env.written if persistent else env)
    key='out' if data.get('output_alias') and output_bound and not assigned else 'result'
    if data.get('echo_value') and not assigned and key=='result' and '_echo' in env:
        key='_echo'
    send(result=env[key])
    if persistent and stream:
        # Independent bounded frame. Preserve a large valid return even if
        # the additional state cannot fit the established message limit.
        if json.loads(input())!={'session_changes':True}:raise ValueError('unsealed state')
        send(**session_changes(env,funcs,saved,before))
if __name__=='__main__':
    try:run()
    except Exception as e:send(error=type(e).__name__+': '+str(e)[:180])
