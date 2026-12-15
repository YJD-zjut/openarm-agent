"""Small dependency-free boundary checker for archived HA.2 provider records."""
import math

def validate(row):
    def require(test):
        if not test:raise ValueError('provider contract')
    require(row.get('kind')=='provider' and row.get('schema')=='ha.2')
    require(row.get('state') in ('ok','empty','invalid','unknown','error'))
    for k in ('backend','observation','query','id'):
        require(isinstance(row.get(k),str) and row[k])
    for k in ('bgr','depth'):
        require(len(row[k])==64 and all(c in '0123456789abcdef' for c in row[k]))
    for k in ('camera','snapshot_id','revision','intrinsics','T_base_camera'):
        require(bool(row['source'][k]))
    require(type(row['op']) is int and row['op']>=0)
    require(math.isfinite(row['sim_time']) and math.isfinite(row['elapsed']) and row['elapsed']>=0)
    a=row['regions']
    require(isinstance(a,list) and bool(a)==(row['state']=='ok'))
    seen=set()
    for obj in a:
        token=obj['id']
        require(isinstance(token,str) and token and token not in seen)
        seen.add(token)
        x,y,r,b=obj['box_px']
        require(all(type(n) is int for n in [x,y,r,b,obj['pixels']]))
        require(0<=x<r<=384 and 0<=y<b<=384 and 0<obj['pixels']<=(r-x)*(b-y))
        require(obj['score'] is None or math.isfinite(obj['score']))
