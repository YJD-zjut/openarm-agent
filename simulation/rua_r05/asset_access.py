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


def remember_write(index,saved,key,call_id,entry,receipt):
    """Bind the producing invocation, never claim the origin of each value."""
    output=receipt.get('output') or {}
    if not isinstance(key,str) or 'result' not in output:
        return
    index.pop(key,None)
    if key not in saved or saved[key] is not output['result']:
        return
    end=receipt.get('body') or {}
    index[key]=(saved[key],dict(call_id=call_id,status=receipt.get('status'),
        entry_view=entry,return_state=end.get('id'),return_steps=end.get('steps'),
        return_sim_s=end.get('time'),scope='Program boundaries only. Values may use older, multiple or no observations.'))


def with_source(asset,index,saved):
    item=asset.get('workspace')
    if not item:return asset
    key=item['key']
    if key not in index or key not in saved:return asset
    original,history=index[key]
    if original is not saved[key]:return asset
    return dict(asset,workspace=dict(item,writer=deepcopy(history)))
