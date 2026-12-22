"""Historical reads across two existing stores; no promotion or execution."""
from copy import deepcopy


def read(assets,saved,key=None):
    named=assets.read()
    if key is None:
        return dict(named,workspace_keys=list(saved),
                    workspace_scope='Current session saved results only; historical unverified values.')
    if not isinstance(key,str) or not key:raise ValueError('nonempty key required')
    persistent=key in named['keys']
    workspace=key in saved
    if not persistent and not workspace:raise ValueError('unknown asset key')
    out=assets.read(key) if persistent else dict(authority='historical data only')
    if workspace:
        out=dict(out,workspace=dict(key=key,value=deepcopy(saved[key]),
                 provenance='Current session Workspace saved dictionary; original per-value provenance not indexed.',
                 verification='unverified',persistence='session memory only'))
    out['same_key_in_both_stores']=persistent and workspace
    return out
