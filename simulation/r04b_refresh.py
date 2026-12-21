"""Opt-in single refresh with snapshot-independent body reads. No write or rebinding."""
from r04b_session import Session
from r03c import protocol

class Refresh(Session):
    defer_refresh_image=True
    def parse_calls(self,choice,snapshot,*,spatial):
        batch=super().parse_calls(choice,snapshot,spatial=spatial)
        if not spatial or len(batch)<2 or any(name!='invalid_batch' for _,name,_ in batch):
            return batch
        calls=choice['message']['tool_calls']
        names=[c['function'].get('name') for c in calls]
        if names.count('observe')!=1 or any(n not in ('observe','read_body_state','hand_geometry') for n in names):
            return batch
        # A snapshot-dependent read after a refresh could silently query a different view.
        # Permit only no-argument reads of the same frozen physical state.
        parsed=protocol(choice,snapshot,spatial=spatial,additional_reads=('observe',))
        if any(args or n not in names for _,n,args in parsed):return batch
        return parsed
