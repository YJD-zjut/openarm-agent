"""Read-only sidecar for the single reviewed witness."""
import hashlib
import json
from pathlib import Path
from r01_scope import Scope


class RecordedScope(Scope):
    def sample(self,d,index,terminal=False):
        contacts=[]
        for c in d.contact[:d.ncon]:
            ids=[int(c.geom1),int(c.geom2)]
            bodies=[int(self.m.geom_bodyid[g]) if g>=0 else None for g in ids]
            contacts.append([ids,bodies,float(c.dist),int(c.efc_address)])
        with (self.path.parent/'pairs.jsonl').open('a') as stream:
            print(json.dumps([self.key,index,terminal,float(d.time),contacts]),file=stream)
        return super().sample(d,index,terminal)


def bind(out,boxes=None):
    import r01_scope
    from robosuite.utils.binding_utils import MjSim
    original=MjSim.from_xml_string
    def verify(xml):
        raw=xml.encode()
        digest=hashlib.sha256(raw).hexdigest()
        (out/'actual.xml').write_bytes(raw)
        if digest!=Path(__file__).with_name('r01_first_xml.sha256').read_text().strip():
            raise RuntimeError('fixture XML changed')
        if boxes:
            from r03e_boxes import adapt
            (out/'source.xml').write_bytes(raw)
            xml=adapt(xml,boxes)
            (out/'actual.xml').write_bytes(xml.encode())
        return original(xml)
    MjSim.from_xml_string=staticmethod(verify)
    r01_scope.Scope=RecordedScope


def images(out,index,count,obs,time):
    hashes={name:hashlib.sha256(value.tobytes()).hexdigest()
            for name,value in obs.items() if name.endswith(('_image','_depth'))}
    with (out/'source.jsonl').open('a') as stream:
        print(json.dumps(dict(packet=index,last_step=count,sim_time=time,
                              source='env.step returned obs',hashes=hashes)),file=stream)
