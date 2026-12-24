"""Compose two independent reads of already named plans, preserving actor checks."""
from r03c import protocol
from rua_r05.plan_image_view import PlanImageMixin


class PlanReads(PlanImageMixin):
    def parse_calls(self,choice,snapshot,*,spatial):
        old=super().parse_calls(choice,snapshot,spatial=spatial)
        if not (spatial and snapshot and len(old)>1 and
                all(n=='invalid_batch' and a.get('error')=='unsafe concurrent actions'
                    for _,n,a in old)):
            return old
        if self.diagnostic or self.unknown or self.readonly or self.log.inflight:
            return old
        names={c['function']['name'] for c in choice['message']['tool_calls']}
        if 'route_options' not in names or names-{'route_options','plan_image','hand_geometry'}:
            return old
        return protocol(choice,snapshot,spatial=True,additional_reads=('route_options','plan_image'))
