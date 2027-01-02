"""Local Qwen4 adapter and explicit simulation GPT option to the same Pilot/Native loop.

No new credentials in the simulator, retries or action privileges. Use
physical body and actor history unmodified. One client for actor and draft.
"""
from hashlib import sha256
import io, base64, json, os
from pathlib import Path
from time import monotonic_ns
import threading
from uuid import uuid4
from PIL import Image

from harness01.context import compact
from r01_v2_agent import send_http
from r01_v2_count import token_batch, count, usage
from r04b_window import room
from rua_r08m.episode import HERE
from rua_r08m.foundation.pilot import Pilot
from rua_r08m.foundation.profile import configure
from rua_r08m.foundation.controls import checks
from rua_r08m.foundation.retime import load
from rua_r08m.foundation.upstream import library
from .local_clip import predict
from .fixtures import RELOCATION,TRACKING,FOLLOWUP,USER_EVENTS,ROUTED,FLEX,PACKED,PACKED_FEEDBACK,CARRY_INPUTS,CROSSING,PREFERRED,OFFSET,SPAN


def enc(v):
    return json.dumps(v,allow_nan=False).encode()


def hashes(ms):
    return [sha256(base64.b64decode(v['image_url']['url'].split(',',1)[1],validate=True)).hexdigest()
            for m in ms if isinstance(m.get('content'),list) for v in m['content'] if v['type']=='image_url']


def read_profile(q):
    # Standalone motion image reading only: no tools or actuator authority.
    ms=q.get('messages') or []
    return (q.get('tools')==[] and len(ms)==2 and ms[0].get('role')=='system'
            and isinstance(ms[0].get('content'),str)
            and ms[0]['content'].startswith('OpenArm right arm. Read only.')
            and ms[1].get('role')=='user' and len(hashes(ms))==2)


def adapt(q, *, light_visual=False):
    if (q['profile']!='openarm-g-native' or q['model']!='qwen4' or
            'max_tokens' in q or q['temperature']!=0 or
            q['reasoning_effort']!=('none' if light_visual and read_profile(q) else 'low')):
        raise ValueError('not the local open cognition contract')
    wire=compact({k:v for k,v in q.items() if k!='profile'})
    audit=dict(image_sha=hashes(q['messages']))
    def measure(n):
        return count(dict(wire,max_tokens=n),audit,output_limit=n,adaptive=True,engine_window=(n!=1),
                     text_diagnostic=not audit['image_sha'],native_openarm=True,allow_none=light_visual)
    with token_batch() as cache:
        length=measure(1)
        if length>=32760:
            return None,audit
        cap=room(length)
        if measure(cap)!=length:
            raise ValueError('unstable rendering')
    audit['tokenizer']=cache
    return dict(wire,max_tokens=cap),audit


class Desktop:
    def __init__(self,path,*,light_visual=False,external=False):
        self.external=external
        self.light_visual=light_visual
        self.path=path
        path.mkdir(mode=0o700)
        self.lock=threading.Lock()
        self.healthy=True
        self.seen=set()
        self.n=0
        self._measured=None

    def preflight(self,q):
        # A tokenizer request has no SSE, request id, tools, or model result.
        # Bind only this exact encoding for reuse by the immediate submit.
        if self.external or not self.healthy or self.lock.locked():
            return None
        self._measured=None
        identity=sha256(enc(q)).hexdigest()
        wire,details=adapt(q,light_visual=self.light_visual)
        self._measured=(identity,wire,details)
        return details['expected']

    def local_input(self,q,identity):
        prior=self._measured
        self._measured=None
        if prior and prior[0]==identity:
            return prior[1],dict(prior[2],precount_reused=True)
        return adapt(q,light_visual=self.light_visual)

    def __call__(self,q):
        # Native.join owns coordination. Reject any accidental concurrent write
        # to the same local inference slot or use after unknown delivery.
        if not self.lock.acquire(blocking=False):
            raise RuntimeError('overlap on inference slot')
        try:
            if not self.healthy:
                raise RuntimeError('quarantined')
            self.healthy=False
            turn=self.n
            self.n+=1
            rec=dict(received_ns=monotonic_ns(),turn=turn,input_sha=sha256(enc(q)).hexdigest(),
                     client_request_id=uuid4().hex)
            def save(ext,b):
                with (self.path/f'{turn}.{ext}').open('xb') as f:
                    f.write(b)
            site=dict(profile=q['profile'],capacity=32768,client_request_id=rec['client_request_id'])
            try:
                expected_model='qwen4'
                if self.external:
                    from . import simulation_gpt as gateway
                    expected_model=gateway.MODEL
                    site['capacity']=gateway.ACCOUNTING
                    wire,details=gateway.adapt(q,turn)
                else:
                    wire,details=self.local_input(q,rec['input_sha'])
                rec.update(details)
                if wire is None:
                    terminal='external_budget' if self.external else 'context_limit'
                    rec.update(terminal=terminal,submitted=False)
                    return dict(site,error=terminal)
                raw=enc(wire)
                save('wire',raw)
                rec.update(submitted=True,sha256=sha256(raw).hexdigest(),submit_ns=monotonic_ns())
                save('submit',enc(rec))
                if self.external:
                    status,body=gateway.send(getattr(self,'stream_session',None),turn,wire)
                elif wire.get('stream'):
                    from .stream import send
                    status,body=send(self.stream_session,turn,raw,float('inf'),timeout=None)
                else:
                    status,body=send_http(raw,float('inf'),timeout=None)
                rec.update(reply_ns=monotonic_ns(),status=status,reply_sha=sha256(body).hexdigest())
                save('raw',body)
                if status!=200:
                    rec['terminal']='http_error'
                    return dict(site,error='service_exception')
                out=json.loads(body)
                if (out.get('model')!=expected_model or not out.get('id') or out['id'] in self.seen
                        or set(site).intersection(out)):
                    raise ValueError('reply identity')
                self.seen.add(out['id'])
                rec['usage']=out.get('usage')
                try:
                    if self.external:
                        gateway.account(out)
                    else:
                        usage(rec['expected'],out,output_limit=wire['max_tokens'])
                except (ValueError,KeyError,TypeError):
                    rec['terminal']='accounting_error'
                    return dict(site,error='accounting_error',usage=out.get('usage'))
                rec['terminal']='received'
                self.healthy=True
                return dict(out,**site)
            except Exception as exc:
                rec.update(error=type(exc).__name__,detail=str(exc)[:300],terminal='unknown' if
                           rec.get('submitted') else 'configuration_error')
                if not rec.get('submitted'):
                    return dict(site,error='configuration_error')
                raise
            finally:
                save('log',enc(rec))
        finally:
            self.lock.release()


class LocalPilot(Pilot):
    # The laptop used a separate remote SAM3 endpoint and a remote CLIPSeg.
    # Never dispatch to either. Only the already installed CPU CLIPSeg is available.
    local_clip=staticmethod(predict)

    def failure(self,out):
        if getattr(self,'external',False) and isinstance(out,dict) and out.get('error')=='external_budget':
            return 'external_budget'
        return super().failure(out)

    def setup(self):
        cfg,api,task,budget=super().setup()
        keep=[t for t in api if t['function']['name']!='segment_view']
        if len(keep)!=len(api)-1 or 'segment' not in [t['function']['name'] for t in keep]:
            raise ValueError('review changed perception surface')
        return cfg,keep,task,budget

    def call(self,s,name,args,events):
        if name=='segment_view':
            return dict(error='unavailable_local_sam3',executed=False)
        return super().call(s,name,args,events)

    def begin(self,sim,hist,events):
        from backend import put
        hist=super().begin(sim,hist,events)
        path=sim.run/'registration.json'
        data=json.loads(path.read_bytes())
        if getattr(self,'external',False):
            from .simulation_gpt import deployment
            put(path,dict(data,model=deployment(),budget='external simulation protocol',
                          clip='local CPU CLIPSeg',sam3='absent'))
            return hist
        put(path,dict(data,model='Qwen4-35B-A3B-NVFP4 Basalt local; low, temperature 0',
                      visual_reader_effort='none' if self.light_visual else 'low',
                      budget='32768 context with 8 engine slack; no session cap',
                      clip='local CPU CLIPSeg',sam3='absent; no network dispatch'))
        return hist


def local_actor(feedback='visual',history='compact',geometry='raw',fixture='ordinary',defer_visual=False,light_visual=False,workspace='off'):
    relative=geometry=='relative'
    mapped=geometry=='observed'
    inspection=geometry=='inspection' or mapped
    clearance=geometry=='clearance' or inspection
    table_window=history=='table_window'
    linked=history=='linked_window' or table_window
    rolling=history=='rolling_window' or linked
    measured=history=='measured_window' or rolling
    events=history=='event_window' or measured
    if events and not clearance:
        raise ValueError('event window is a local paired comparison')
    # GPT has its own wire parser and accounting, without the local tokenizer.
    external_view=mapped and (fixture in CARRY_INPUTS or fixture in SPAN) and history=='receipts'
    if clearance and not events and history!='current_window' and not external_view:
        raise ValueError('probe view requires the local receipt and current-window profile')
    departure=geometry=='departure' or clearance
    if departure and (fixture not in FLEX or workspace!='coder'):
        raise ValueError('source support requires the isolated paired workspace')
    seeded=geometry=="seeded" or relative or departure
    if seeded:
        geometry="batch"
    base=LocalPilot
    if geometry in ('bound','desk','area','batch'):
        from .reach import Reach
        class Measured(Reach, LocalPilot):
            pass
        base=Measured
    elif geometry!='raw':
        raise ValueError(geometry)
    if geometry in ('area','batch'):
        from .area import BodyHints
        class Guide(BodyHints,base):
            batch=geometry=='batch'
        base=Guide
    if relative:
        from .relative import Relative
        class RelativeDisplay(Relative,base):
            pass
        base=RelativeDisplay
    if workspace not in ('off','offer','request','notebook','indexed','duplex','coder','coder-sealed'):
        raise ValueError(workspace)
    coder=workspace in ('coder','coder-sealed')
    if workspace!='off' and not coder:
        from .arm_cell import interface
        base=interface(base,notebook=workspace in ('notebook','indexed','duplex'),
                       project_cells=workspace in ('indexed','duplex'),early=workspace=='duplex')
    if workspace in ('request','notebook','indexed','duplex','coder','coder-sealed') and fixture not in RELOCATION:
        raise ValueError('code request registered for relocation only')
    current_window=history=='current_window' or events
    task_window=history=='task_window' or current_window
    window=history=='vision_window' or task_window
    receipts=history=='receipts' or window
    if window and workspace!='coder':
        raise ValueError('vision_window requires recall tools in the streamed workspace')
    if receipts:
        if workspace not in ('coder','coder-sealed','duplex'):
            raise ValueError('receipt projection requires streamed program access')
        history='journal'
    watch=history in ('watch','watch_cue')
    if history in ('surface','cue','watch_cue'):
        from .trace_view import interface as reference
        base=reference(base,quote=history!='surface')
        history='journal'
    if watch:
        if feedback!='visual':
            raise ValueError('surface reading is a visual profile only')
        history='journal'
    if history=='glance':
        from .glance import interface as show_highlights
        base=show_highlights(base)
        history='journal'
    build=configure(base,observations='stream',lowering='encoder-ruckig',
                    history=history,feedback=feedback)
    if coder:
        # Export the method list *after* the monitor's dynamic schema extensions.
        from .arm_cell import interface
        build=interface(build,project_cells=True,early=workspace=='coder',coder=True)
    if geometry in ('desk','area','batch'):
        from .table_reference import IndependentPlane
        class Desk(IndependentPlane,build.sim_class):
            pass
        build.sim_class=Desk
    if seeded:
        from .seeded import Fill
        class Seeded(Fill,build.sim_class):
            pass
        build.sim_class=Seeded
    if fixture in ROUTED:
        if not seeded:
            raise ValueError('routed preview requires seeded search')
        if fixture in FLEX:
            from .entry import flexible
            build=flexible(build,feedback=fixture in PACKED_FEEDBACK)
        else:
            from .entry import Routed
            class WithRoute(Routed,build.sim_class):
                pass
            build.sim_class=WithRoute
    if fixture in PACKED:
        from .packet import PackedHistory
        class Packed(PackedHistory,build.sim_class):
            pass
        build.sim_class=Packed
    if departure:
        from .liftoff import SourceSupport
        class Departure(SourceSupport,build.sim_class):
            pass
        build.sim_class=Departure
    if defer_visual and feedback!='visual':
        raise ValueError('delay is a control for visual requests')
    if fixture.startswith(('delivery-','custody-','later-','latest-')):
        from .routing import experiment
        actor=experiment(build,fixture)
    elif fixture in RELOCATION:
        if fixture in TRACKING:
            if not coder:
                raise ValueError('tracking comparison requires the program surface')
            from .follow import bind
            build=bind(build,fixture)
        if inspection:
            from .inspection import bind as inspections
            build=inspections(build)
        if fixture in CROSSING:
            from .landing import bind as landing
            build=landing(build,fixture)
        if fixture in CARRY_INPUTS:
            from .carry_change import bind as carry_change
            build=carry_change(build,fixture)
        if fixture in USER_EVENTS:
            if not coder:
                raise ValueError('operator comparison requires the program surface')
            from .steering import bind
            build=bind(build,'redirect_short' if fixture=='redirect_routed' else fixture)
        if fixture in ('north','flex_north'):
            from rua_r05m.session_binding import fingerprint
            from rua_r08m.e2 import Paced
            class North(build):
                def setup(self):
                    cfg,tools,task,limit=super().setup()
                    # Use the earlier scene, not the policy, of R08 E2.
                    reference=Paced(task=task,semantic_port=0).setup()[0]
                    for key in ('objects','shapes09','case'):
                        cfg[key]=reference[key]
                    self.digest=fingerprint(cfg)
                    return cfg,tools,task,limit
            build=North
        prompt=Path(__file__).with_name('code_relocate.txt') if workspace in ('request','notebook','indexed','duplex','coder','coder-sealed') else HERE/'relocate.txt'
        if fixture in PREFERRED:
            prompt=prompt.with_name('code_preferred.txt')
        if fixture in OFFSET:
            prompt=prompt.with_name('code_offset.txt')
        actor=build(task=prompt.read_text().strip(),semantic_port=0)
    else:
        from rua_r08m.foundation.indicator import SignalMaterial, SignalSetup, CASES, TASK
        if fixture not in CASES:
            raise ValueError(fixture)
        class Lamp(SignalMaterial, build.sim_class):
            pass
        class Trial(SignalSetup, build):
            sim_class=Lamp
        task=TASK.replace('The cube is a signal lamp.',
                          'The initially blue cube is the signal lamp, not the longer yellow box.')
        actor=Trial(task=task,semantic_port=0)
        actor.case=fixture
    if light_visual and feedback!='visual':
        raise ValueError('alternate profile for visual reading only')
    actor.receipt_view=receipts
    actor.vision_window=window
    actor.task_window=task_window
    actor.current_window=current_window
    actor.observed_sweep=mapped
    actor.clearance_view=clearance and not external_view
    actor.event_window=events
    actor.measured_window=measured
    actor.rolling_window=rolling
    actor.linked_window=linked
    actor.table_window=table_window
    actor.watch_visual=watch
    actor.light_visual=light_visual
    actor.defer_visual=defer_visual
    return actor


def ready():
    import http.client
    c=http.client.HTTPConnection('127.0.0.1',11439,timeout=5)
    try:
        c.request('GET','/v1/models')
        entry,=json.load(c.getresponse())['data']
    finally:
        c.close()
    if (entry['id'],entry['status']['value'],entry['meta']['n_ctx'])!=('qwen4','loaded',32768):
        raise ValueError('local Basalt site')
    checks()
    return dict(id=entry['id'],status=entry['status']['value'],context=32768)


def start(tag,feedback='visual',history='compact',geometry='raw',fixture='ordinary',defer_visual=False,light_visual=False,workspace='off',*,external=False):
    from study import run
    import mujoco, numpy, scipy, cv2
    from backend import put
    folder=Path(os.environ['R04_OUTPUT'])
    # The inherited solve recorder associates pre-integration contacts to
    # the post-step sample for one specific simulator build. Fail before
    # scene creation on package or shared-library version mismatch.
    if (mujoco.__version__,mujoco.mj_versionString())!=('3.6.0','3.6.0'):
        raise RuntimeError('rua_f.sensor requires isolated MuJoCo 3.6.0')
    if external:
        from . import simulation_gpt
        checks()
        deployment=simulation_gpt.deployment()
    else:
        deployment=ready()
    library()
    load()
    policy=local_actor(feedback,history,geometry,fixture,defer_visual,light_visual,workspace)
    policy.external=external
    cfg,tools,task,budget=policy.setup()
    if 'ContactClock' in [b.__name__ for b in policy.sim_class.__mro__] or budget is not None:
        raise ValueError('wrong controller profile')
    next_task=Path(__file__).with_name('code_next.txt') if workspace in ('request','notebook','indexed','duplex','coder','coder-sealed') else HERE/'next.txt'
    follow=[next_task.read_text().strip()] if fixture in FOLLOWUP else []
    put(folder/'binding.json',dict(tag=tag,deployment=deployment,
         packages=[mujoco.__version__,numpy.__version__,scipy.__version__,cv2.__version__],
         case=cfg['case'],config=cfg,feedback=feedback,history=history,geometry=geometry,tools=[t['function']['name'] for t in tools],
         fixture=fixture,defer_visual=defer_visual,light_visual=light_visual,
         **({'workspace':workspace} if workspace!='off' else {}),
         instruction_sha=[sha256(t.encode()).hexdigest() for t in [task,*follow]]))
    model=Desktop(folder/'requests',light_visual=light_visual,external=external)
    path=run(tag, model=model, effort='low',limit=None,experiment=policy,
             followup_tasks=follow)
    print('run',path.name,flush=True)
