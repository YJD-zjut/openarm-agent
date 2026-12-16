"""Single-writer episode ledger. No controller, evaluator or inference imports."""
import hashlib
import json
import uuid
from pathlib import Path


class Episode:
    def __init__(self, folder, *, body, policy, capability, episode=None):
        self.id = episode or uuid.uuid4().hex
        if not self.id.isalnum():
            raise ValueError("episode id")
        self.file = (Path(folder)/(self.id+".jsonl")).open("x")
        self.seq = 0
        self.pending = {}
        self.op = 0
        self.locked = False
        self.obs = None
        self.inflight = None
        self.emit("start", body=body, policy=policy, capability=capability)

    def emit(self, kind, **fields):
        self.seq += 1
        key = f"{self.id}/{self.seq}"
        self.file.write(json.dumps(dict(id=key, kind=kind, **fields),allow_nan=False)+"\n")
        self.file.flush()
        return key

    def observe(self, snapshot, cameras, steps):
        if self.inflight or not snapshot or not cameras:
            raise ValueError("invalid observation")
        self.obs = self.emit("observation",snapshot=snapshot,operation=self.op,
                             cameras=cameras,steps=steps)
        return self.obs

    def decide(self, observation, source, intent, *, support=(), adopted=None):
        if observation != self.obs or not self.obs or self.inflight:
            raise ValueError("stale observation")
        if source not in ("self","assisted","external","deterministic","replay"):
            raise ValueError("source")
        if source=="assisted" and not support:
            raise ValueError("missing advice reference")
        if adopted is not None and adopted not in support:
            raise ValueError("unlinked adoption")
        key=self.emit("decision",observation=observation,source=source,intent=intent,
                      support=list(support),adopted=adopted)
        self.pending[key]=observation
        return key

    def begin(self, decision, expected_op):
        if self.locked or self.inflight or expected_op!=self.op:
            raise ValueError("busy, locked or stale operation")
        if not self.obs or self.pending.get(decision)!=self.obs:
            raise ValueError("foreign, reused or superseded decision")
        execution=self.emit("execution",decision=decision,observation=self.obs,expected_op=self.op)
        self.inflight=(execution,decision,self.obs)
        del self.pending[decision]
        return execution

    def finish(self, execution, result):
        if not self.inflight or self.inflight[0]!=execution:
            raise ValueError("unmatched receipt")
        _,decision,obs=self.inflight
        end=result.get("operation_number",self.op)
        status=result["status"]
        partial=status=="partial" and getattr(self,"window46",False)
        if not partial and status not in ("read","motion_completed","interrupted","not_started","unknown"):
            raise ValueError("invalid status")
        if end-self.op != int(partial or status in ("motion_completed","interrupted")) and status!="unknown":
            raise ValueError("operation discontinuity")
        if status in ("interrupted","unknown"):
            self.locked=True
        if partial or status in ("interrupted","unknown","motion_completed"):
            self.obs=None
        self.op=end
        self.inflight=None
        digest=hashlib.sha256(json.dumps(result,sort_keys=True,allow_nan=False).encode()).hexdigest()
        return self.emit("experience",observation=obs,decision=decision,execution=execution,
                         status=status,operation=end,receipt_hash=digest,admission="unreviewed")
