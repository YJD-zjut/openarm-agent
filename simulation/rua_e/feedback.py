"""Localized descriptions and evidence links. No action selection or permissions."""
from pathlib import Path
import json
import sys
from rua_e.variants import Named
from rua_perception.physical import infer,run,put


def links(report):
    rows=[]
    for result in report['results']:
        for r in result['regions']:
            ev=r['evidence']
            if ev['region_id']!=r['region_id']:
                raise ValueError('mask mismatch')
            rows.append(dict(query=result['backend']['description'],mask_label=r['display_label'],
                 surface_indices_with_centre_in_mask=[v['index'] for v in ev['correspondence'] if v['centre_in_mask']]))
    return dict(camera=report['source']['camera'],snapshot_id=report['source']['snapshot_id'],
                associations=rows,meaning='Pixel overlap only. Mask labels and zero-based surface indices are different. No identity or permission implied.')


class Measured(Named):
    def setup(self):
        cfg,api,prompt,budget=super().setup()
        for tool in api:
            f=tool['function']
            if f['name']=='execute_robot_action':
                f['description']+=' 位移按所选frame解释。滑块数值增大为张开。持物release要求当前快照、双侧接触及有效桌面支撑，不含下降。'
            if f['name']=='place_on_support':
                f['description']+=' 目标为负载中心Base XY米，桌面高度由执行器计算。'
            if f['name']=='prepare_grasp_preview':
                f['description']+=' 新有效试算替换旧预览，即使新搜索未找到解。'
        return cfg,api,prompt,budget

    def call(self,s,n,a,ev):
        r=super().call(s,n,a,ev)
        if n=='segment':
            return dict(mask_surface_links=links(r),**r)
        if n in ('get_robot_state','execute_robot_action','execute_grasp_attempt','place_on_support'):
            r=dict(current_snapshot_id=s.snap,**r)
        if r.get('reason')=='release_interlock':
            r=dict(**r,interlock='current contact or support requirement not met; no release')
        return r

def contrast(root):
    # Do not infer correspondence from an index, image label or target text.
    w=json.loads((root/'EM-X02/wire.json').read_bytes())
    m=w['messages'][-1]
    r=json.loads(m['content'])
    m['content']=json.dumps(dict(mask_surface_links=links(r),**r),ensure_ascii=False)
    dest=root/'EM-X03'
    dest.mkdir(exist_ok=False)
    put(dest/'wire.json',w)
    put(dest/'response.json',infer(w))

if __name__=='__main__':
    if sys.argv[1]=='A06':
        print(run('EM-A06',model=infer,experiment=Measured('E03','place'),limit=512))
    else:
        contrast(Path(sys.argv[1]))
