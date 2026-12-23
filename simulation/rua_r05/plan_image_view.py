"""Optional explicit visualization of an existing fresh preview, no execution."""
import base64,hashlib,io,json
from r01_short import tool
from rua_r05.plan_image import draw
from PIL import Image


class PlanImageMixin:
    def parse_calls(self, choice, snapshot, *, spatial):
        parsed = super().parse_calls(choice, snapshot, spatial=spatial)
        if not (spatial and snapshot and not getattr(self, 'diagnostic', False)
                and len(parsed) > 1 and all(name == 'invalid_batch' and
                    args.get('error') == 'unsafe concurrent actions'
                    for _, name, args in parsed)):
            return parsed
        if any(call['function']['name'] != 'plan_image'
               for call in choice['message']['tool_calls']):
            return parsed
        # Pure projections, individually source-checked by the actor. The
        # existing message loop preserves each image after its own receipt.
        from r03c import protocol
        return protocol(choice, snapshot, spatial=True, additional_reads=('plan_image',))

    @property
    def model_tools(self):
        tools=super().model_tools
        if self.diagnostic:return tools
        return tools+[tool('plan_image',
            'Optionally view the current-jaw hand collision-geometry projection at an existing preview last sampled pose on its source camera. Orange hand, cyan pads; no occlusion handling. Derivative illustration, not actual executed hand, object identity or clearance certificate. No motion. Requires unchanged original capture/binding.',
            dict(ref=dict(type='string'),camera=dict(type='string',enum=['agentview','robot0_eye_in_hand'])),['ref','camera'])]

    def actor(self,cid,name,args):
        if name!='plan_image'or self.diagnostic:return super().actor(cid,name,args)
        if not cid or cid in self.seen:raise ValueError('duplicate call')
        self.seen.add(cid)
        parent=getattr(self,'active_id',None)
        self.event('g2_intent',cid=cid,parent=parent,tool=name,args=args,source=self.source if not parent else 'delegated')
        self.event('plan_image_request',call_id=cid,args=args,source=self.source)
        try:
            if self.unknown or self.readonly or self.log.inflight:raise ValueError('no confirmed stationary source')
            if not isinstance(args,dict)or set(args)!={'ref','camera'}or not isinstance(args['ref'],str)or args['camera']not in('agentview','robot0_eye_in_hand'):
                raise ValueError('ref and camera required')
            ref=args['ref']
            if ref not in self.plans or ref not in self.paths:raise ValueError('unknown preview')
            rec=self.plans[ref];state=self.current()
            source=self.snapshot
            same=bool(source and rec['snapshot']==source['snapshot_id'])
            if not self.check_binding(rec,state,same):raise ValueError('source changed; historical preview remains readable via inspect_plan')
            self.log.decide(self.log.obs,self.source,dict(name=name,args=args,call_id=cid,state_id=state['id']))
            image,meta=draw(self.arm.run/'actual.xml',self.arm.data,rec,self.paths[ref],args['camera'],source_snapshot=source)
            buf=io.BytesIO();Image.fromarray(image).save(buf,format='PNG');raw=buf.getvalue()
            key=hashlib.sha256(cid.encode()).hexdigest()
            folder=self.arm.run/'plan-images';folder.mkdir(exist_ok=True)
            path=folder/(key+'.png');report=folder/(key+'.json')
            with path.open('xb')as f:f.write(raw)
            with report.open('x')as f:json.dump(meta,f,allow_nan=False)
            result=dict(status='read',ref=ref,camera=args['camera'],source_state_id=rec['state'],source_snapshot_id=rec['snapshot'],
                image_path=str(path.relative_to(self.arm.run)),image_sha256=hashlib.sha256(raw).hexdigest(),
                metadata=meta,new_capture=False,executed=False,execution_authorization=None)
            caption='Derivative hand projection from existing capture and preview, not a new observation or actual hand movement. '+json.dumps(dict(ref=ref,camera=args['camera'],source_snapshot_id=rec['snapshot'],source_state_id=rec['state'],image_sha256=result['image_sha256']))
            self.extra=dict(role='user',content=[dict(type='text',text=caption),dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(raw).decode()))])
        except (ValueError,OSError,KeyError,TypeError)as exc:
            result=dict(status='not_started',dispatched=False,reason=str(exc))
        self.event('plan_image_result',call_id=cid,result=result)
        self.event('g2_result',cid=cid,parent=parent,status=result['status'],execution=None)
        return self.feedback(cid,result)
