"""Read-only observer on the same real OpenArm integration as V01.
No observation response can dispatch or interrupt a physical operation.
"""
import base64
import io
import json
import time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from backend import put
from rua_g2.service import Native,PROFILE
from rua_r04.live import Active,Live
from rua_r04.witness import developer


def infer(folder,pair):
    content=[dict(type='text',text='同一时刻的胸部和腕部图。黄盒是否已离桌？简答依据，无法确认可答未知。')]
    for e in pair:
        with np.load(folder/'stream'/e['file']) as f:
            buf=io.BytesIO()
            Image.fromarray(f['rgb']).save(buf,format='PNG')
            url='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
            content.append(dict(type='image_url',image_url=dict(url=url)))
    wire=dict(profile=PROFILE,model='qwen4',temperature=0,reasoning_effort='low',
              messages=[dict(role='user',content=content)],tools=[])
    put(folder/'observer.wire.json',wire)
    t=time.monotonic_ns()
    r=Native(16384)(wire)
    end=time.monotonic_ns()
    put(folder/'observer.reply.json',r)
    return dict(start_ns=t,reply_ns=end,error=r.get('error'),delivery=r.get('delivery'),
                evidence=[x['evidence'] for x in pair],sim_s=pair[0]['time_s'])


class Observer(Live):
    future=None
    consumed=False

    def sample(self):
        super().sample()
        if self.future is None and self.d.time>=1.0:
            pair=self.stream.log[-2:]
            assert pair[0]['state_id']==pair[1]['state_id']
            self.pool=ThreadPoolExecutor(1)
            self.future=self.pool.submit(infer,self.run,pair)

    def collect(self,final):
        if self.future and not self.consumed and (final or self.future.done()):
            self.consumed=True
            r=self.future.result()
            r.update(polled_ns=time.monotonic_ns(),polled_sim_s=self.d.time,
                     final=final,policy_consumed=False,dispatched=False)
            put(self.run/'observer.clock.json',r)
            print('observer',r)

    def _integrate(self):
        self.collect(False)
        super()._integrate()

    def close(self):
        try:
            self.collect(True)
        finally:
            if self.future:self.pool.shutdown()
            super().close()


class Probe(Active):
    sim_class=Observer


if __name__=='__main__':developer(Probe)
