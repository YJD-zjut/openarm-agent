"""Independent OpenArm policy entry, existing task and guards plus optional evidence views."""
import sys
from rua_r05m.evidence import EvidenceView
from rua_r05m.client import MonitoredService
from study import run
if __name__=='__main__':
 tag,condition,port=sys.argv[1:]
 if condition not in ('change','constant','other'):raise ValueError('unregistered condition')
 model=MonitoredService(262144,port=int(port),timeout=10,thinking=False,run_id=tag)
 print(run(tag,model=model,experiment=EvidenceView(condition),effort='low',limit=None))
