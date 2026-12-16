from r01_bound import Bound

k = ('x','v')
bad = [('p','a')]
for name, scans, n, ack, end, status in [
    ('tail_only',[(i,[]) for i in range(1,26)],1,True,bad,'interrupted'),
    ('gap',[(1,[]),(3,[])],1,True,[],'unknown'),
    ('missing',[(1,None)],1,True,[],'unknown'),
    ('zero_with_event',[(1,bad)],0,True,[],'unknown'),
    ('lost',[(1,bad)],1,False,[],'unknown'),
    ('bad_count_tail',[],None,False,bad,'unknown'),
    ('empty_future',[],4,True,[],'unknown'),
    ('duplicate',[(1,[]),(1,[])],1,True,[],'unknown'),
    ('clean',[(i,[]) for i in range(1,26)],1,True,[],'segment_finished')]:
    a=Bound(*k,25,'down',{'p':'palm'},[],[('palm','down')],True)
    result=[a.record(k,(1,i),cs) for i,cs in scans]
    if name=='missing':assert result[0].reason=='missing_scan'
    r=a.seal(k,n,ack,((1,26),end))
    assert r.status==status and r.stop_confirmed is None and r.loaded
    if end or name in ('lost','zero_with_event'):assert r.first.reason=='forbidden'
    assert a.record(k,(2,1),bad).reason=='late' and a.seal(k,0,True,None) is r
    print(name,r.status,r.first)
for other in [('z','v'),('x','stale')]:
    a=Bound(*k,1,'close',{},[],[])
    assert a.record(other,(1,1),bad).reason=='foreign'
    assert a.seal(k,1,True,((1,2),[])).status=='unknown'
for action in ['close','carry','release']:
    a=Bound(*k,1,action,{'f':'finger'},[('finger','id',action)],[])
    assert not a.record(k,(1,1),[('f','id')])
    assert a.seal(k,1,True,((1,2),[])).status=='segment_finished'
print('identity, revision, late, repeated ACK, bound fingers pass')
