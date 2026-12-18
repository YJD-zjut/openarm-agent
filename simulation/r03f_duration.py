"""Opt-in receipt projection. Never replace existing fields or infer motion from intent."""
def project(r):
    p=r.get('physical_feedback')
    body=r.get('body')
    if (r.get('status') not in ('motion_completed','partial','interrupted') or
            not r.get('execution') or r.get('actual_steps') is not None or
            not p or p.get('stop')=='unknown' or not body or body.get('status')!='confirmed'):
        return r
    a,b,n=p.get('start_step'),p.get('end_step'),p.get('actual_steps')
    if (any(type(x)!=int for x in (a,b,n,r.get('steps'),body.get('steps'))) or
            not 0<=a<=b or b-a!=n or not b==r['steps']==body['steps']):
        return r
    return dict(r,actual_steps=n)

def summarize(r):
    """Preserve the source payload. Add the sourced duration to a projected receipt."""
    if r.get('step_scope',{}).get('this_dispatch') is not None:return r
    q=project(r)
    if q is r:return r
    from r03c_terminal import scoped
    return scoped(q)
