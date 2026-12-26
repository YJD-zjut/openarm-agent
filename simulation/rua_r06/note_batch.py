"""Isolated parser candidate for independent task notes alongside frozen previews.

No entry-point registration. The actor remains serial; no action is sent here.
"""
from r03c import protocol


class NoteBatch:
    def parse_calls(self, choice, snapshot, *, spatial):
        prior = super().parse_calls(choice, snapshot, spatial=spatial)
        if not (spatial and snapshot and len(prior)>1 and all(
                n=='invalid_batch' and a.get('error')=='unsafe concurrent actions'
                for _,n,a in prior)):
            return prior
        if self.unknown or self.diagnostic or self.readonly or self.log.inflight:
            return prior
        calls=choice['message']['tool_calls']
        names=[c['function']['name'] for c in calls]
        # Only include independent work on a frozen observation. No retrieval,
        # body writes, deferred observations or second asset mutation.
        if names.count('save_asset')!=1 or set(names)-{'save_asset','detail','preview_move'}:
            return prior
        parsed=protocol(choice,snapshot,spatial=True,additional_reads=('save_asset','preview_move'))
        if [n for _,n,_ in parsed]!=names:
            return prior
        for cid,n,a in parsed:
            if cid in self.seen:
                return prior
            if n=='save_asset' and (set(a)!={'key','value'} or
                    not isinstance(a['key'],str) or not a['key']):
                return prior
            if n=='detail' and a.get('snapshot_id')!=snapshot.get('snapshot_id'):
                return prior
        return parsed
