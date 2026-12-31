"""F04. Present existing choices without selecting them or changing defaults."""
from copy import deepcopy
from r03c import protocol

GRIP = (
    'Default 12 steps then continuous drive during moves. Optional drive_steps pulses then holds jaw target. '
    'Measure gap and drift. Close and supported opening track dispatch pose by default. '
    'For table-supported opening, two distinct options:\n'
    'Arm: default pose tracking OR stabilize_release=true (velocity damping) OR '
    'release_control="zero_increment" (no damping, can drift).\n'
    'Contact: default table; release_continuity="hand_or_table" stops on even brief loss of both '
    'table and confirmed opposed carriage within relative-motion limits. '
    'release_continuity="supported_open" requires release_control="zero_increment" AND confirmed '
    'dispatch table contact. It permits transient gaps within pad half-length limits on hand drift '
    'and object clearance, requires table again at end. No mode guarantees stable placement.'
)


class Presentation:
    @property
    def model_tools(self):
        tools=deepcopy(super().model_tools)
        for tool in tools:
            f=tool['function']
            if f['name']=='gripper':
                p=f['parameters']['properties']
                if ('supported_open' in p.get('release_continuity',{}).get('enum',[])
                    and 'zero_increment' in p.get('release_control',{}).get('enum',[])
                    and 'stabilize_release' in p):
                    f['description']=GRIP
            if f['name']=='maintain_pose':
                f['description']+=' Airborne holding guards against table recontact. Deliberate descent is separate (lower_until_support).'
        return tools

    def parse_calls(self, choice, snapshot, *, spatial):
        prior=super().parse_calls(choice,snapshot,spatial=spatial)
        if not (spatial and len(prior)>1 and all(n=='invalid_batch' and
                a.get('error')=='unsafe concurrent actions' for _,n,a in prior)):
            return prior
        if self.unknown or self.readonly or self.diagnostic or self.log.inflight:
            return prior
        names={v['function']['name'] for v in choice['message']['tool_calls']}
        if 'sensor_history' not in names or names-{'sensor_history','surface_point','camera_state'}:
            return prior
        # Serial reads. A historical photograph never provides an action snapshot.
        parsed=protocol(choice,snapshot,spatial=True,additional_reads=('sensor_history',))
        for cid,name,args in parsed:
            if cid in self.seen or name not in names or (name=='camera_state' and args):
                return prior
            if name=='surface_point' and (not snapshot or not snapshot.get('snapshot_id') or
                    args.get('snapshot_id')!=snapshot['snapshot_id']):
                return prior
        return parsed  # r01_a11.point revalidates pixels and live state at dispatch


class WorkspaceOffer:
    """Opt-in interface treatment. Only name and freedom to choose organization."""
    @property
    def model_tools(self):
        tools=deepcopy(super().model_tools)
        for tool in tools:
            f=tool['function']
            if f['name']=='workspace':
                f['description']=('For this comparison, try organizing your own operations in a multi-line '
                                  'workspace program when useful. You may still choose individual tools '
                                  'or finish instead. '+f['description'])
        return tools


class ProgramMode:
    """Isolated interface comparison. Retain task, all tools and normal validation."""
    guidance=(
        ' In this interface comparison prefer a workspace Python program for actions you '
        'choose to organize together. Write the code yourself. Each call() sees its '
        'actual result; camera images reach you after the program returns. '
        'Individual tools remain available, and you can finish at any time.'
    )

    def prepare_context(self,payload,spent):
        if (not self.diagnostic and not self.readonly and not self.unknown
                and any(t['function']['name']=='workspace' for t in payload['tools'])):
            first,*rest=payload['messages']
            if first['role']!='system':
                raise ValueError('unbound role')
            first=dict(first,content=first['content']+self.guidance)
            payload=dict(payload,messages=[first,*rest])
        return super().prepare_context(payload,spent)
