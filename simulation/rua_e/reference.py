"""Optional exact references to measured mask/patch pairs, scoped to one trial."""
from copy import deepcopy
import hashlib
import json


class References:
    def __init__(self):
        self.records={}

    def offer(self,report,surfaces):
        """Use only the trusted server-side segment result and original surface list."""
        src=report['source']
        offered=[]
        for result in report['results']:
            for item in result['regions']:
                e=item['evidence']
                if e['region_id']!=item['region_id'] or any(e['source'][k]!=src[k] for k in src if k!='historical'):
                    raise ValueError('mask_provenance')
                for link in e['correspondence']:
                    if not link['centre_in_mask'] or link['centre_depth_to_top_m'] is None:
                        continue
                    j=link['index']
                    if type(j) is not int or not 0<=j<len(surfaces):
                        raise ValueError('surface_identity')
                    record=dict(snapshot_id=src['snapshot_id'],view=src['camera'],index=j,
                                region=e['region_id'],surface=deepcopy(surfaces[j]))
                    token='patch_'+hashlib.sha256(json.dumps(record,sort_keys=True,allow_nan=False).encode()).hexdigest()[:16]
                    if self.records.setdefault(token,record)!=record:
                        raise ValueError('reference_conflict')
                    offered.append(dict(query=result['backend']['description'],mask=item['display_label'],
                        patch_ref=token,index=j,top_m=surfaces[j]['top'],rgb=surfaces[j]['rgb']))
        return dict(snapshot_id=src['snapshot_id'],camera=src['camera'],patches=offered,
                    scope='Each reference is a visible centre inside a mask. Multiple or wrong matches possible. No object verification.')

    def resolve(self,args,current,views):
        a=dict(args)
        if 'patch_ref' not in a:
            return a
        r=self.records.get(a.pop('patch_ref'))
        if r is None:
            raise ValueError('unknown_patch_reference')
        if not current or r['snapshot_id']!=current:
            raise ValueError('historical_patch_reference')
        for k in ('snapshot_id','view','index'):
            if k in a and a[k]!=r[k]:
                raise ValueError('inconsistent_patch_reference')
            a[k]=r[k]
        items=views.get(a['view'],[])
        if a['index']>=len(items) or items[a['index']]!=r['surface']:
            raise ValueError('surface_changed')
        return a


def schema(tool):
    out=deepcopy(tool)
    f=out['function']
    if f['name']=='prepare_grasp_preview':
        f['description']+=' 也可直接用当前segment返回的patch_ref代替三项索引。选择权由你保留，参考不保证身份。'
        params=f['parameters']
        original=params.pop('required')
        params['properties']['patch_ref']={'type':'string'}
        params['anyOf']=[{'required':original},{'required':['patch_ref']}]
    return out
