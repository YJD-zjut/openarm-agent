"""No controller. Inject lost and foreign ACKs after dispatch."""
from r01_session_test import Stub, Session, tempfile, Path
from r01_reconcile import REV

class Fault(Stub):
    isolated_r01=True
    audit_revision=REV

    def dispatch_checked(self,ex,cmd,start):
        self.expected=ex
        self.moves+=1
        if self.fail=='lost':
            raise TimeoutError
        return dict(execution=ex if self.fail!='foreign' else 'old',
                    revision='old' if self.fail=='version' else REV,
                    status='unknown' if self.fail=='uncertain' else 'segment_finished')

for case in ('lost','foreign','version','uncertain'):
    with tempfile.TemporaryDirectory() as tmp:
        arm=Fault(Path(tmp))
        arm.fail=case
        s=Session(arm,'bound-witness','deterministic')
        def close(key):
            return s.call(key,'gripper',{'command':'close'},s.current()['id'])
        receipt=close('first')
        assert receipt['status']=='unknown' and receipt['execution']==arm.expected
        assert receipt['revision']==REV and s.unknown and s.log.locked
        assert close('first')['status']=='not_started' and close('new')['status']=='unknown'
        assert arm.moves==1
        s.close()
        print(case,'unknown, request identity retained, no replay')
