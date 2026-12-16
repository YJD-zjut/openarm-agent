"""Synthetic transport only; historical records exercise the actual verifier."""
import json,sys,tempfile
from pathlib import Path
from r01_session_test import Stub,Session
from r01_ack import confirm,REV,digest
from r01_reconcile import load


class Backend(Stub):
    isolated_r01=True
    audit_revision=REV

    def dispatch_checked(self,ex,cmd,start):
        self.moves+=1
        n = 0 if self.fail=='zero' else 2 if self.fail=='short' else 12
        self.data['steps']+=n
        def record(e,s,n):
            return dict(receipt=dict(execution=e,status='segment_finished',first=None,
                        steps=n,stop_confirmed=None),revision=REV,cmd=cmd,start=s,end=s+n,
                        error='',errors=[])
        row=record(ex,start,n)
        lines=[record('init',0,10),row]
        proof=dict(command_hash=digest(cmd),audit_hash=digest(row),execution=ex,
                   revision=REV,steps=n,status='segment_finished',first=None,stop_confirmed=None)
        if self.fail=='digest':proof['audit_hash']='0'*64
        if self.fail=='missing':del proof['audit_hash']
        if self.fail=='foreign':row['receipt']['execution']='old'
        if self.fail=='duplicate':lines.append(row)
        if self.fail=='order':lines.reverse()
        if self.fail=='wrongcmd':row['cmd']={'grip':-1}
        self.payload=''.join(json.dumps(l)+'\n' for l in lines)
        if self.fail!='late':self.path.write_text(self.payload)
        return proof


for case in ('digest','missing','foreign','duplicate','order','late','wrongcmd','zero','short',None):
    with tempfile.TemporaryDirectory() as tmp:
        a=Backend(Path(tmp))
        a.fail=case
        a.path=a.run/'control'/'audit.jsonl'
        a.path.parent.mkdir()
        s=Session(a,'bound-witness','deterministic')
        def call(k):return s.call(k,'gripper',dict(command='close'),s.current()['id'])
        r=call('first')
        if case:
            assert s.unknown and s.log.locked and r['status']=='unknown'
            if case=='late':a.path.write_text(a.payload)
            assert call('second')['status']=='unknown' and a.moves==1
        else:assert r['status']=='motion_completed' and not s.unknown
        s.close()
        print(case,r['status'],s.log.locked,a.moves)

for folder in sys.argv[1:]:
    h,w,_=load(Path(folder))
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'control'/'audit.jsonl'
        path.parent.mkdir()
        for i,e in enumerate([x for x in h if x['kind']=='boundary'],1):
            path.write_text(''.join(json.dumps(x)+'\n' for x in w[:i+1]))
            row=w[i]
            confirm(Path(tmp),dict(execution=e['execution'],revision=REV),row['cmd'],row['start'],
                    dict(steps=row['end'],error=row['error']),e['proof'])
        print(Path(folder).name,len(w)-1,'historical ACKs')
