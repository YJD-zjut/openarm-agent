from r01_b4_tracking import compare
p=[[0,0],[1,0],[1,1]]
a=compare(p,[[0,0],[1,0],[1,1]])
b=compare(p,[[0,0],[0,1],[1,1]])
c=compare(p,[[0,0],[1,0],[.5,0],[1,1]])
assert a['max_cross_track']==0 and a['end_error']==0
assert b['end_error']==0 and b['max_cross_track']>.5
assert c['backtrack']>.49
for ref,obs in (([[0,0],[0,0]],[[0,0]]),([[0,0],[1,0]],[[float('nan'),0]])):
 try:compare(ref,obs)
 except ValueError:continue
 raise AssertionError('invalid input accepted')
print('same endpoint divergent paths distinguished, backtracking and invalid inputs detected')
