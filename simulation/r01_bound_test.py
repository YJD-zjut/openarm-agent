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

for name, seq, n, ack, tail_key, tail, expect in [
    ('tail_event_with_unknown_steps',[],None,False,k,((1,26),bad),'unknown'),
    ('missing_scan_immediate',[(1,None)],1,True,k,((1,26),[]),'unknown'),
    ('sequence_gap',[(1,[]),(3,[])],3,True,k,((1,76),[]),'unknown'),
    ('tail_only_but_claim_4_steps',[],4,True,k,((1,26),[]),'unknown'),
    ('zero_steps_after_dispatch',[(1,bad)],0,True,k,((1,1),bad),'unknown'),
    ('late_event_old_execution',[(2,[])],2,True,k,((1,26),[]),'unknown'),
    ('duplicate_receipt_after_unknown',[(1,bad)],1,False,k,((1,26),[]),'unknown'),
    ('mapping_revision_mismatch',[(1,[])],1,True,('x','old'),((1,26),[]),'unknown'),
    ('legitimate_empty_scan',[(1,[])],1,True,k,((1,26),[]),'unknown'),
    ('zero_confirmed',[],0,True,k,((0,26),[]),'segment_finished'),
    ('wrong_terminal',[(i,[]) for i in range(1,26)],1,True,k,((2,26),[]),'unknown')]:
    a=Bound(*k,25,'down',{'p':'palm'},[],[('palm','down')],True)
    immediate=[a.record(k,(1,i),cs) for i,cs in seq]
    r=a.seal(tail_key,n,ack,tail)
    assert r.status==expect and r.loaded and r.stop_confirmed is None
    if name=='legitimate_empty_scan':assert immediate==[None]
    if name=='mapping_revision_mismatch':assert a.late and r.first.reason=='foreign'
    assert a.record(('old','v'),(1,1),bad).reason=='late'
    assert a.seal(k,0,True,((0,26),[])) is r
    print(name,r.status,r.first)
