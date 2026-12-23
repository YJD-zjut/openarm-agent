"""Optional named task assets alongside the inherited action/program interfaces."""
from r01_short import tool
from r04b_previews import PreviewSet
from rua_r05.assets import Assets
from rua_r05.asset_access import read as read_assets,remember_write,with_source
from rua_r05.memory import Memory
from rua_r05.task_context import retain_task,project_goal
from r03c import protocol


class Session(PreviewSet):
    def parse_calls(self,choice,snapshot,*,spatial):
        result=super().parse_calls(choice,snapshot,spatial=spatial)
        if not (len(result)>1 and all(name=='invalid_batch' and
                args.get('error')=='unsafe concurrent actions' for _,name,args in result)):
            return result
        # Parsing only. Each tool still validates its real snapshot/state at
        # dispatch. Preview storage cannot authorize or execute a movement.
        additional={'experience','read_asset','query_memory','read_review'}
        if getattr(self,'roll_comparison_enabled',False) and not self.diagnostic:
            additional.add('compare_rolls')
        names={c['function']['name'] for c in choice['message']['tool_calls']}
        # R04 Refresh defers a single new frame until after all tool receipts.
        # Named asset reads do not use or change the current camera binding.
        if 'observe' in names:
            if (not spatial or getattr(self,'diagnostic',False) or
                getattr(self,'readonly',False) or getattr(self,'unknown',False) or
                not self.defer_refresh_image or 'read_asset' not in names or
                names-{'observe','read_asset','hand_geometry','read_body_state'}):
                return result
            parsed=protocol(choice,snapshot,spatial=True,additional_reads=('observe','read_asset'))
            if sum(n=='observe' for _,n,_ in parsed)!=1:
                return result
            for _,n,args in parsed:
                if n not in names or (n!='read_asset' and args):
                    return result
                if n=='read_asset' and args and (set(args)!={'key'} or
                        not isinstance(args['key'],str) or not args['key']):
                    return result
            return parsed
        if 'preview_move' in names:
            if not spatial or not snapshot:
                return result
            additional=additional|{'preview_move'}
        if not names & additional:
            return result
        try:
            return protocol(choice,snapshot,spatial=spatial,additional_reads=additional)
        except (ValueError,TypeError,KeyError):
            return result

    def feedback(self,cid,result):
        from rua_r05.ack_context import enrich
        return super().feedback(cid,enrich(result,getattr(self,'last_unverified_ack',None)))

    def event(self,kind,**data):
        result=super().event(kind,**data)
        if kind=='unverified_ack':
            from copy import deepcopy
            self.last_unverified_ack=deepcopy(data)
        if kind=='research_followup':
            self.goal_history_start=len(getattr(self,'history',[]))
            self.active_task=data['task']
            self.active_task_event=result
        return result

    def prepare_context(self,payload,spent):
        wire=super().prepare_context(payload,spent)
        if getattr(self,'point_sheet',False):
            from rua_r05.point_sheet import expand
            wire=expand(self,wire,self.history)
        if getattr(self,'motion_sheet',False):
            from rua_r05.motion_history import expand
            wire=expand(self,wire,self.history)
        if getattr(self,'task_boundaries',False):
            from rua_r05.paged_evidence import expand
            wire=expand(self,wire,self.history)
        if getattr(self,'dispatch_scope',False) and self.diagnostic:
            from rua_r05.dispatch_scope import expand
            wire=expand(self,wire)
        return wire

    def indexed(self,wire):
        # Applied before the inherited real template capacity calculation.
        from rua_r05.archive_prompt import project
        present=project_goal if getattr(self,"goal_header",False) else retain_task
        return present(project(super().indexed(wire)),getattr(self,"active_task",None),getattr(self,"active_task_event",None))

    @property
    def model_tools(self):
        tools = super().model_tools
        if getattr(self,'release_scope',False) and not self.diagnostic:
            tools = describe_release(tools)
        if self.diagnostic:
            # Isolation prevents physical commands, not access to existing data.
            # Keep mutations on the original diagnostic path; only pure reads
            # remain available, without capturing or reconciling body state.
            reads=[tool('read_asset', 'Read existing named task assets or Workspace results, including after isolation. Historical unverified data only; no motion, replay or state reconciliation.',
                        dict(key=dict(type='string',minLength=1)),[])]
            if getattr(self,'memory_path',None):
                reads.append(tool('query_memory','Query existing historical experiences after isolation. Conditions and applicability remain unverified; no action or state reconciliation.',
                    dict(text=dict(type='string'),conditions=dict(type='object')),[]))
            return tools+reads
        if getattr(self,'memory_path',None):
            tools = tools + [
                tool('remember_experience', 'Optionally record your experience and conditions for future queries. Your account remains unverified; no knowledge is promoted and no action is replayed.',
                     dict(content={},conditions=dict(type='object')),['content','conditions']),
                tool('query_memory', 'Optionally query historical experiences. Conditions are compared explicitly, including mismatch and unknown. Retrieval does not establish applicability.',
                     dict(text=dict(type='string'),conditions=dict(type='object')),[])]
        return tools + [
            tool('save_asset', 'Save your task data by key. This records your value and its source; it does not validate it or authorize an action. Saving never replays actions.',
                 dict(key=dict(type='string', minLength=1), value={}), ['key','value']),
            tool('read_asset', 'Read named task assets and current-session Workspace saved results by key, or list both stores. Same-name values are returned separately with their sources. Values remain unverified historical data. No motion or replay.',
                 dict(key=dict(type='string', minLength=1)), [])]

    def actor(self, cid, name, a):
        if name=='workspace' and not self.diagnostic and getattr(self,'asset_sources',False):
            view=self.snapshot or {}
            entry={k:view.get(k) for k in ('snapshot_id','state_id')}
            r=super().actor(cid,name,a)
            if not hasattr(self,'asset_writers'):self.asset_writers={}
            remember_write(self.asset_writers,self.saved,a.get('key'),cid,entry,r)
            return r
        if (name not in ('save_asset','read_asset','remember_experience','query_memory') or
                (self.diagnostic and name not in ('read_asset','query_memory'))):
            return super().actor(cid,name,a)
        # Asset access has no dependency on a fresh physical snapshot.
        # Do not dispatch or clear an unknown physical execution.
        if not cid or cid in self.seen:
            raise ValueError('duplicate call')
        self.seen.add(cid)
        if not hasattr(self, 'assets'):
            self.assets = Assets(self.arm.run/'task-assets.jsonl')
        self.event('asset_request',call_id=cid,tool=name,args=a,source=self.source)
        try:
            if name in ('remember_experience','query_memory'):
                if not getattr(self,'memory_path',None):
                    raise ValueError('cross-task memory is not configured')
                if not hasattr(self,'experience_memory'):
                    self.experience_memory=Memory(self.memory_path)
                if name=='remember_experience':
                    if set(a)!={'content','conditions'}:
                        raise ValueError('content/conditions required')
                    result=self.experience_memory.record(a['content'],a['conditions'],
                        dict(call_id=cid,run=self.arm.run.name,source=self.source,
                             verification='agent supplied, unverified'))
                else:
                    if set(a)-{'text','conditions'}:
                        raise ValueError('unexpected query argument')
                    result=self.experience_memory.query(**a)
                r=dict(status='read',memory=result)
            elif name == 'save_asset':
                if set(a) != {'key','value'}:
                    raise ValueError('key/value required')
                row=self.assets.put(a['key'],a['value'],dict(
                    call_id=cid,source=self.source,run=self.arm.run.name,
                    snapshot_id=None if self.snapshot is None else self.snapshot['snapshot_id'],
                    verification='agent supplied, unverified'))
                r=dict(status='read',saved=row)
            else:
                if set(a)-{'key'}:
                    raise ValueError('unexpected argument')
                saved=getattr(self,'saved',{})
                asset=read_assets(self.assets,saved,a.get('key'))
                r=dict(status='read',asset=with_source(asset,getattr(self,'asset_writers',{}),saved))
        except (ValueError,TypeError) as e:
            r=dict(status='not_started',reason=str(e),dispatched=False)
        self.event('asset_result',call_id=cid,result=r)
        return r


def describe_release(tools):
    """Describe only existing capabilities. Never inject action arguments."""
    note = (' During a gap in table contact, supported_open allows temporary loss of '
            'opposed contact while TCP drift and object clearance stay within pad '
            'half-length bounds. It requires table contact again at the end. '
            'With zero_increment there is no pose damping. Neither continuity mode '
            'guarantees stable placement.')
    return [dict(t,function=dict(f,description=f['description']+note))
            if (f:=t['function'])['name']=='gripper' and
            'supported_open' in f['parameters']['properties'].get('release_continuity',{}).get('enum',[])
            else t for t in tools]
