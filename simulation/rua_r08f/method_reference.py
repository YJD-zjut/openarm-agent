"""Lossless Python API reference for the local workspace.

Use PyRUA-Coder's inspect-based keyword renderer. Keep schema-only constraints,
including disjunctions. This changes neither actual functions nor validation.
"""
import ast
import inspect
import json

from .upstream.coder_prompt import _format_parameters


INTRO='\n以下是可用的工具签名和说明。调用写 call("工具名", 参数=值)，不要直接调函数。' \
      '* 后只接受列出的命名参数，= ... 可省略，其他无默认值的参数必填。' \
      'number 为 JSON 数值，Literal 列允许值，Annotated 和额外 JSON Schema 约束同样生效。\n'
TYPES={'str':'string','int':'integer','bool':'boolean','number':'number','dict':'object','list':'array'}
NAMES={v:k for k,v in TYPES.items()}


class OptionalArgument:
    def __repr__(self):
        return '...'


def annotation(schema):
    data=dict(schema)
    typ=data.pop('type')
    result=NAMES[typ]
    if typ=='string' and data.get('enum') and all(type(v) is str for v in data['enum']):
        result='Literal['+','.join(map(repr,data.pop('enum')))+']'
    if typ=='array' and isinstance(data.get('items'),dict):
        result='list['+annotation(data.pop('items'))+']'
    if data:
        result='Annotated['+result+','+repr(data)+']'
    return result


def render(row):
    spec=dict(row['parameters'])
    props=spec.pop('properties')
    if spec.pop('type')!='object' or spec.pop('additionalProperties') is not False:
        raise ValueError('open or nonobject arguments')
    required=spec.get('required',[])
    params=[]
    for name,p in props.items():
        fields=p.copy()
        default=inspect.Parameter.empty
        if name not in required:
            default=fields.pop('default',OptionalArgument())
        params.append(inspect.Parameter(name,inspect.Parameter.KEYWORD_ONLY,default=default,
                                        annotation=annotation(fields)))
    # Preserve ordering and the distinction between an empty list and absent.
    if required==[name for name in props if name in required] and required:
        del spec['required']
    line=row['name']+'('+', '.join(_format_parameters(inspect.Signature(params)))+')'
    if spec:line+='\n  JSON Schema '+json.dumps(spec,separators=(',',':'),ensure_ascii=False,allow_nan=False)
    if '\n' in row['description']:raise ValueError('multiline description')
    return line+'\n  '+row['description']


def recover(node):
    if isinstance(node,ast.Name):return dict(type=TYPES[node.id])
    if not isinstance(node,ast.Subscript):raise ValueError('annotation')
    kind=node.value.id
    if kind=='list':return dict(type='array',items=recover(node.slice))
    if kind=='Literal':
        v=ast.literal_eval(node.slice)
        return dict(type='string',enum=list(v) if type(v) is tuple else [v])
    if kind=='Annotated':
        body,metadata=node.slice.elts
        return dict(recover(body),**ast.literal_eval(metadata))
    raise ValueError('annotation type')


def decode(text):
    """Only parse generated declarations, never user or model code. No eval."""
    lines=iter(text.split('\n'))
    result=[]
    for head in lines:
        node,=ast.parse('def '+head+':\n pass').body
        kw=node.args
        args={}
        required=[]
        for v,default in zip(kw.kwonlyargs,kw.kw_defaults,strict=True):
            arg=recover(v.annotation)
            if default is None:
                required.append(v.arg)
            else:
                val=ast.literal_eval(default)
                if val is not Ellipsis:arg.update(default=val)
            args[v.arg]=arg
        data=dict(type='object',additionalProperties=False,properties=args)
        if required:data['required']=required
        doc=next(lines)
        if doc.startswith('  JSON Schema '):
            data.update(json.loads(doc[len('  JSON Schema '):]))
            doc=next(lines)
        if not doc.startswith('  '):raise ValueError('description')
        result.append(dict(name=node.name,description=doc[2:],parameters=data))
    return result


def reference(rows):
    text='\n'.join(render(r) for r in rows)
    # Keep validation separate. Require full schema reconstruction even for
    # constraints the display adapter has never encountered.
    canonical=lambda x:json.dumps(x,sort_keys=True,allow_nan=False)
    if canonical(decode(text))!=canonical(rows):raise ValueError('method schema mismatch')
    return INTRO+text
