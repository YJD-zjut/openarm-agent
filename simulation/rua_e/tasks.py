"""R03-E development fixtures. Never give cfg, target index or scoring to a policy."""
import hashlib
import json

# table u,v (metres), yaw radians, material, native MJCF primitive, full sizes m
BLUE = (.065,.045,-.1,'blue','box',(.050,.050,.050))
RED = (.067,.048,.1,'red','box',(.050,.050,.050))
ZONE = (.30,-.09)
CASES = {
    'E01': ('绿色圆柱',0, ((-.012,-.128,0.,'green','cylinder',(.054,.053)),RED)),
    'E02': ('黄色长方盒',1, (BLUE,(.015,-.107,.20,'yellow','box',(.078,.049,.052)))),
    'E03': ('蓝色方块',1, ((.063,.05,0.,'green','cylinder',(.054,.053)),(.005,-.139,-.13,'blue','box',(.05,)*3))),
    'E04': ('绿色圆柱',1, (RED,(.018,-.112,0.,'green','cylinder',(.054,.053)))),
    'E05': ('黄色长方盒',0, ((-.009,-.135,-.16,'yellow','box',(.078,.049,.052)),BLUE)),
    'E06': ('蓝色方块',0, ((.021,-.115,.12,'blue','box',(.05,)*3),RED)),
}
HOLDOUT = {'E06'}

def task(key, goal):
    label, index, items = CASES[key]
    if goal not in ('hold','place'):
        raise ValueError('goal')
    cfg = dict(objects=[list(x[:4]) for x in items],
               shapes09=[[x[4],list(x[5])] for x in items],
               case=key+'-'+goal, seed=31, search_seed=3, window04=True,
               free_yaw08=True)
    suffix = '抬离桌面后保持，确认实际效果。'
    if goal=='place':
        cfg['zone'] = list(ZONE)
        suffix = '抬离桌面，放到Base平面(0.30,-0.09)米为中心、半径15毫米的桌面区域，释放撤离并确认实际效果。'
    prompt = '请用右臂自主抓取桌面上的'+label+'，'+suffix
    digest = hashlib.sha256(json.dumps([cfg,index,prompt],sort_keys=True).encode()).hexdigest()
    return cfg,prompt,index,digest

def grade(key,goal,config,report):
    cfg,_,idx,_ = task(key,goal)
    if config!=cfg:
        raise ValueError('configuration mismatch')
    by_id = {o['block']:o for o in report['objects']}
    if len(by_id)!=len(report['objects']) or set(by_id)!={'block0','block1'}:
        raise ValueError('object identity')
    for i,item in enumerate(cfg['objects']):
        if by_id[f'block{i}']['color']!=item[3]:
            raise ValueError('material mismatch')
    target = by_id[f'block{idx}']
    other = by_id[f'block{1-idx}']
    return dict(target=target, other=other, wrong_lift=other['hold_samples_max']>=100,
                disturbed=other['excursion_m']>.005,
                physical=target['held' if goal=='hold' else 'placed'])
