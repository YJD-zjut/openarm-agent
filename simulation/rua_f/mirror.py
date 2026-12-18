"""Counterbalance the actual positions without flipping pixels or identity."""
from .localize import Locate,hashlib,json,sys,infer,run


class Swap(Locate):
    def setup(self):
        cfg,api,prompt,budget=super().setup()
        a,b=cfg['objects']
        a[:2],b[:2]=b[:2],a[:2]
        cfg['case']+='-swapped'
        self.digest=hashlib.sha256(json.dumps([cfg,prompt],sort_keys=True).encode()).hexdigest()
        return cfg,api,prompt,budget


if __name__=='__main__':
    print(run(sys.argv[1],model=infer,experiment=Swap(sys.argv[2],'hold'),limit=512))
