"""Compact large query results without replacing any physical observation.

As in the OpenHands pipeline, operate on a rendered view of atomic events.
The original Native receipts remain separately accessible by parent and child
ID. All code, outputs, instructions, images and the last body sample stay.
No new calls or changes to the session's authorization or validity clocks.
"""
import json
from .cell_view import compact,exact,eligible
from .clearance_view import view
from .linked_window import stationary
from .prior import concise
from .rolling_window import sample,confirmed,roll


def table(result):
    """Keep every row, yaw, rejection kind and ordered pair; link numeric
    per-check details to the original probe rather than rounding distances."""
    if (not result.get('full_receipt') or result.get('executed') is not False
            or result['dispatch_authorization'] is not None or not result.get('checks')
            or not result.get('rows') or result.get('error')):
        return result
    codes=[]
    index=[]
    for c in result['checks']:
        if set(c)-{'result','lower_tcp_above_table_m','first_predicted_pair'}:return result
        pair=c.get('first_predicted_pair')
        if pair is not None and (not isinstance(pair,list) or len(pair)!=3):return result
        k=[c['result'],*(pair[:2] if pair else [])]
        if k not in codes:codes.append(k)
        index.append(codes.index(k))
    rows=[]
    for r in result['rows']:
        if 'error' in r:
            rows.append(r)
            continue
        trials=r['yaw_deg_check_index0']
        if not trials or any(type(i) is not int or not 0<=i<len(index) for _,i in trials):
            return result
        if r['nominal_clear'] is not any(codes[index[i]][0]=='nominal_clear' for _,i in trials):
            return result
        rows.append(dict(r,yaw_deg_check_index0=[[y,index[i]] for y,i in trials]))
    shown=dict(result,checks=codes,rows=rows,
        probe_view='checks = [result, first predicted pair if available]. Per-angle signed '
                   'gaps and heights in full_receipt. These are dry runs.')
    return shown if len(compact(shown))<len(compact(result)) else result


def compress(run,bound,messages):
    """Only called on bound workspace pairs from clearance_view. Include a
    query in the table only if the already delivered view is exactly rebuilt.
    A newer sample is not a claim that an earlier scene was unchanged.
    """
    out=list(messages)
    edits=[]
    roll(run,bound,out,edits,linked=True,residuals=True)
    latest=None
    for i,key,original in reversed(bound):
        if not original.get('components'):continue
        known=eligible(original)
        if not (known or stationary(run,original) or confirmed(run,original)):continue
        msg=out[i]
        packet=json.loads(msg['content'])
        children=packet.get('components')
        if (not children or msg['tool_call_id']!=key or packet.get('full_receipt',key)!=key
                or len(children)!=len(original['components'])
                or any(c['id']!=v['id'] or c['tool']!=v['tool'] for c,v in
                       zip(children,original['components'],strict=True))):
            continue
        changed=False
        snap=None
        newer=latest
        for c,raw in zip(children,original['components'],strict=True):
            r=raw['result']
            if c['tool']=='get_robot_snapshot':
                marker=sample(raw)
                snap=r if marker else None
                if not marker:continue
                if latest is None:latest=marker
                if (not newer or marker[0]>newer[0] or marker[1]>newer[1]
                        or not exact(c['result'],r)):continue
                brief=concise(r,c['id'])
                for k in ('surfaces','from_origin'):
                    if k in r:brief[k]=r[k]
                if len(compact(brief))<len(compact(r)):
                    c['result']=brief
                    changed=True
            elif (known and c['tool']=='placement_probes' and r.get('rows') and snap and
                  r.get('snapshot_id')==snap['snapshot_id'] and c['result'].get('checks')):
                v=view(r,snap,c['id'],offsets=True,row_errors=True)
                if not exact(c['result'],v):continue
                shorter=table(v)
                if shorter is not v:
                    c['result']=shorter
                    changed=True
            else:
                snap=None
        if not changed:continue
        text=compact(dict(packet,full_receipt=key))
        if len(text)<len(msg['content']):
            out[i]=dict(msg,content=text)
            if key not in edits:edits.append(key)
    return out,edits


def preflight(run,bound,q,limit,measure):
    """Reuse the local high-water mark after image management and validate
    the exact rendering again. Never add a model request or shrink a grant."""
    base=measure(q)
    result=dict(limit=limit,before=base,parents=[],after=base)
    if type(base) is not int or base<=limit or not bound:return q,result
    try:
        alt,keys=compress(run,bound,q['messages'])
    except (ArithmeticError,ValueError,TypeError,KeyError,AttributeError,IndexError) as exc:
        return q,dict(result,unavailable=type(exc).__name__)
    if not keys:return q,result
    draft=dict(q,messages=alt)
    n=measure(draft)
    if type(n) is not int or not 0<n<base:return q,result
    return draft,dict(result,parents=keys,after=n)
