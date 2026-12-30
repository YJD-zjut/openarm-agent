"""Isolated Panda fixture adaptation. Slot names are legacy XML links, not semantics."""
import hashlib,math
from pathlib import Path
from xml.etree import ElementTree as ET
import numpy as np
from rua_e.tasks import task

ROOT=Path('runs/cross14/4102')
PINS={'states.npy':'e7c65cd098302ae20fc0402fb6f7b288ef06b524b7e184bafb71f7e9a63f389d',
      'cameras.json':'9decefb1cb26da71cf58a725b535bdd2eb1e1ecbf0a804af3a234a371cc824dc',
      'task.bddl':'4a4e545483a3fe30cf0ef3dc05bfe5e6ad5e37c94b4376dfa73fe1b60e75b319'}
COLORS={'green':'.06 .75 .18 1','red':'1 .04 .04 1','blue':'.04 .12 1 1','yellow':'1 .85 .02 1'}
SLOTS=('ketchup_1_main','bbq_sauce_1_main')

FRESH = {'R04A': ((.029,.086,.28),(.101,-.076,-.35)),
         'R04B': ((.045,-.086,.32),(-.032,.090,.14)),
         'R04C': ((.012,-.055,-.47),(.084,.102,.55)),
         'R04D': ((.031,.071,-.51),(.082,-.104,.43)),
         'R04E': ((.063,-.068,.18),(-.016,.12,.29)),
         'R04F': ((.025,.074,-.21),(.089,-.074,.04)),
         'R04G': ((.036,-.034,-.22),(.054,.128,.07)),
         'R08X': ((.055,.153,.32),(-.065,-.124,-.22)),
         'R08Y': ((-.009,-.127,-.16),(.069,.044,.1)),
         'R08Z': ((-.009,-.127,-.16),(-.115,-.036,-.09)),
         'R07W': ((-.025,-.104,.16),(.105,.14,-.16)),
         'R05W': ((-.085,.145,-.21),(.120,-.145,.04))}

def layout(key):
    if key not in FRESH:
        return task(key,'hold')[0]
    cfg=task({'R04A':'E02','R04B':'E05','R04C':'E02','R04D':'E05','R04E':'E02','R04F':'E05','R04G':'E02','R08X':'E05','R08Z':'E05','R08Y':'E05','R07W':'E05','R05W':'E05'}[key],'hold')[0]
    if key=='R08X':cfg['objects'][0][3],cfg['objects'][1][3]='green','red'
    if key=='R04G':cfg['objects'][0][3]='red'
    for obj,pose in zip(cfg['objects'],FRESH[key]):
        obj[:3]=pose
    return cfg

def config(key,*,paced=False):
    if key not in ('E02','E05',*FRESH):raise ValueError('unsupported development scene')
    return dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',
                r03d_support='table_paced' if paced else 'table_anchor',r03e_boxes=key)

def timed(key,mode):
    if key!='E02' or mode not in ('D1','D2'):raise ValueError('timed fixture')
    return dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03e_boxes=key,r02_clock=mode)

def verify(cfg,states,index,d46,cap):
    key=cfg['r03e_boxes']
    expected=timed(key,cfg["r02_clock"]) if "r02_clock" in cfg else config(key,paced=cfg.get("r03d_support")=="table_paced")
    if cfg!=expected or index!=0 or not d46 or cap!=375 or Path(states).resolve()!=(ROOT/'states.npy').resolve():
        raise ValueError('isolated fixture')
    for name,digest in PINS.items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:raise ValueError(name)
    return key

def initial(key,row):
    config(key)
    cfg=layout(key)
    a=row.copy()
    for j,(x,y,yaw,color) in enumerate(cfg['objects']):
        offset=(10,24)[j]
        a[offset:offset+7]=[x,y,cfg['shapes09'][j][1][2]/2+.001,math.cos(yaw/2),0,0,math.sin(yaw/2)]
    return a

def adapt(xml,key):
    config(key)
    if hashlib.sha256(xml.encode()).hexdigest()!=Path('r01_first_xml.sha256').read_text().strip():
        raise ValueError('source XML')
    cfg=layout(key)
    tree=ET.fromstring(xml)
    for j,name in enumerate(SLOTS):
        body=tree.find(f".//body[@name='{name}']")
        typ,full=cfg['shapes09'][j]
        if typ!='box':raise ValueError('box clearance only')
        geoms=body.findall('geom')
        for g in geoms:body.remove(g)
        size=' '.join(str(x/2) for x in full)
        for i in range(len(geoms)):
            g=geoms[i]
            g.set('type','box')
            g.set('size',size)
            g.set('pos','0 0 0')
            g.set('quat','1 0 0 0')
            for k in ('mesh','material','density'):g.attrib.pop(k,None)
            g.set('mass','0.055' if i==1 else '0')
            if i>1:
                # robosuite resolves every legacy geom by name during reset.
                g.attrib.update(group='5',contype='0',conaffinity='0')
            g.set('rgba',COLORS[cfg['objects'][j][3]] if not i else '0 0 0 0')
            body.insert(i,g)
    if key in ('R05W','R07W','R08X','R08Y','R08Z'):
        # Scene intervention only: keep body/geom IDs and masses for legacy
        # reset/binding, remove non-task distractors from both vision/contact.
        for name in ('basket_1_main','salad_dressing_1_main','alphabet_soup_1_main',
                     'cream_cheese_1_main','milk_1_main'):
            body=tree.find(f".//body[@name='{name}']")
            if body is None:raise ValueError('missing distractor '+name)
            body.set('gravcomp','1')
            for geom in body.iter('geom'):
                geom.attrib.update(rgba='0 0 0 0',contype='0',conaffinity='0')
    return ET.tostring(tree,encoding='unicode')

def check(m):
    if m.geom_bodyid[6]!=1 or list(m.geom_bodyid[[69,72]])!=[15,17]:raise ValueError('hand binding')
    for j,b in enumerate((19,21)):
        ids=np.where(m.geom_bodyid==b)[0]
        if m.body(b).name!=SLOTS[j] or len(ids)<2 or not np.isclose(m.body_mass[b],.055):
            raise ValueError('slot binding')
        a,c=ids[:2]
        for g in ids[2:]:
            if (m.geom_contype[g] or m.geom_conaffinity[g] or m.geom_rgba[g,3]!=0 or
                not np.array_equal(m.geom_size[g],m.geom_size[c]) or
                not np.array_equal(m.geom_pos[g],m.geom_pos[c]) or
                not np.array_equal(m.geom_quat[g],m.geom_quat[c])):
                raise ValueError('inactive alias')
        if not (m.geom_type[a]==m.geom_type[c]==6 and np.array_equal(m.geom_size[a],m.geom_size[c])
                and m.geom_contype[a]==m.geom_conaffinity[a]==0 and m.geom_contype[c]):
            raise ValueError('collision pairing')
