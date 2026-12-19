"""Screen against visible occupancy. Never infer payload ownership from a proposal box."""
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse.csgraph import connected_components
from r01_a11_guard import PAD

def attached(m,d,pts,x,r,lo,hi,previous=None,packet=None):
    # Opposed-contact gate enforced by caller. Find one connected visible component
    # supported near BOTH real pads. No class names, body ids or object coordinates.
    keep=np.zeros(len(pts),bool)
    if m.ngeom<=max(PAD):return keep
    centers=d.geom_xpos[list(PAD)]
    gap=np.linalg.norm(centers[0]-centers[1])
    if not gap:return keep
    # Only query nearby points; sparse voxel graph prevents dense all-pairs memory.
    eps=.003  # same depth band as visible_clouds; association hypothesis only
    local=(pts-x)@r.as_matrix()
    select=np.flatnonzero((np.abs(local)<=gap+eps).all(axis=1))
    if not len(select):return keep
    cells,inv=np.unique(np.floor(local[select]/eps),axis=0,return_inverse=True)
    inv=inv.reshape(-1)
    t=cKDTree(cells)
    _,ids=connected_components(t.sparse_distance_matrix(t,3**.5,output_type='coo_matrix'),directed=False)
    group=ids[inv]
    pad=np.zeros(len(select),bool)
    both=None
    for g,c in zip(PAD,centers):
        p=(pts[select]-c)@d.geom_xmat[g].reshape(3,3)
        near=(abs(p)<=m.geom_size[g]+eps).all(axis=1)
        pad |= near
        here=set(group[near])
        both=here if both is None else both & here
    if len(both)!=1:return keep
    which=select[group==next(iter(both))]
    # Fail closed for an under-specified volume. Do not clip a component into a
    # payload, nor swallow remote points when a user expands its bounds.
    if ((local[which]>=lo)&(local[which]<=hi)).all():keep[which]=True
    if keep.any() and previous is not None:
        # A separate grazing-depth fragment must be pad-local, newly present
        # and wholly inside the declaration. No distant component expansion.
        for label in set(group[pad])-both:
            ids=select[group==label]
            if (pad[group==label].all() and
                    ((local[ids]>=lo)&(local[ids]<=hi)).all() and
                    newly_occupied(pts[ids],previous,eps).all()):
                keep[ids]=True
        if packet is not None:
            # Never erase arbitrary points in an expanded proposal. The
            # fragment must lie beside a pad seed in the image and within
            # the measured jaw neighborhood, with prior dual free space.
            seed=pad & keep[select]
            eligible=~keep[select] & newly_occupied(pts[select],previous,eps)
            adjacent=grazing(pts[select],eligible,seed,packet)
            connected=select[adjacent]
            if not ((local[connected]>=lo)&(local[connected]<=hi)).all():
                keep[:]=False
            else:
                keep[connected]=True
    return keep

def sweep_links(tree,m,d,shapes,prior):
    """Broad phase sphere then hull of collision vertices, not the visual AABB."""
    from scipy.spatial.transform import Rotation
    from scipy.spatial import ConvexHull
    from itertools import product
    hits={}
    now={}
    for g,n,b in shapes:
        R=Rotation.from_matrix(d.geom_xmat[g].reshape(3,3))
        pos=d.geom_xpos[g].copy()
        now[g]=(pos,R)
        if g not in prior:continue
        x,r=prior[g]
        j=m.geom_dataid[g]
        if j<0:
            vertices=np.array(list(product((-1,1),repeat=3)))*m.geom_size[g]
        else:
            i=m.mesh_vertadr[j]
            vertices=m.mesh_vert[i:i+m.mesh_vertnum[j]]
        radius=np.linalg.norm(vertices,axis=1).max()
        pad=radius*(1-np.cos((r.inv()*R).magnitude()/2))
        near=tree.data[tree.query_ball_point((x+pos)/2,radius+np.linalg.norm(pos-x)/2+pad)]
        if not len(near):continue
        v=np.vstack((x+r.apply(vertices),pos+R.apply(vertices)))
        near=near[((near>=v.min(0)-pad)&(near<=v.max(0)+pad)).all(axis=1)]
        if not len(near):continue
        planes=ConvexHull(v).equations
        count=sum(int(((p@planes[:,:3].T+planes[:,3])<=pad).all(axis=1).sum())
                  for p in np.array_split(near,1+len(near)//256))
        if count:hits[str(g)]=count
    return hits,now

def pixel_clouds(s,data):
    # B2 subpixel convention: index+0.5 in the OpenGL viewport. Project
    # measured depth and self mesh rays through the same pixel centers.
    from r01_b2 import rays,kinds,maximum_filter
    out={}
    for c in ('agentview','robot0_eye_in_hand'):
        z,k,t=(data[c+i] for i in ('_z','_K','_T'))
        y,x=np.indices(z.shape)
        self_z=rays(s,data,c,.5)
        mask=(kinds(z,self_z,.003)=='occupied') & (z < -maximum_filter(np.where(self_z>0,-self_z,-np.inf),size=3)-.003)
        mask &= np.isfinite(z)&(z>0)
        ray=np.column_stack(((x[mask]+.5-k[0,2])/k[0,0],(y[mask]+.5-k[1,2])/k[1,1],np.ones(mask.sum())))
        out[c]=t[:3,3]+(ray*z[mask,None])@t[:3,:3].T
    return out

def newly_occupied(pts,previous,band):
    # Independent depth evidence from BOTH cameras before closing. Outside
    # the common field of view, or behind a previous surface, remains unknown.
    result=np.ones(len(pts),bool)
    for cam in ('agentview','robot0_eye_in_hand'):
        z,k,t=(previous[cam+i] for i in ('_z','_K','_T'))
        q=(pts-t[:3,3])@t[:3,:3]@k.T
        good=(q[:,2]>0)&np.isfinite(q).all(axis=1)
        denom=np.where(good,q[:,2],1)
        i,j=np.floor(q[:,:2]/denom[:,None]).astype(int).T
        good &= (i>=0)&(j>=0)&(i<z.shape[1])&(j<z.shape[0])
        ids=np.flatnonzero(good)
        depth=z[j[ids],i[ids]]
        good[ids] &= np.isfinite(depth)&(depth>q[ids,2]+band)
        result &= good
    return result

def grazing(pts,eligible,seed,packet):
    """One projected edge only, no chaining. Require indistinguishable RGB
    under uint8 quantization and common shading change, at measured depth."""
    out=np.zeros(len(pts),bool)
    for cam in ('agentview','robot0_eye_in_hand'):
        z,k,t=(packet[cam+i] for i in ('_z','_K','_T'))
        q=(pts-t[:3,3])@t[:3,:3]@k.T
        ij=q[:,:2]/np.where(q[:,2]>0,q[:,2],1)[:,None]
        uv=np.floor(ij).astype(int)
        hit=(q[:,2]>0)&(uv>=0).all(1)&(uv<z.shape[::-1]).all(1)
        ids=np.flatnonzero(hit)
        x,y=uv[ids].T
        hit[ids] &= np.isclose(z[y,x],q[ids,2],rtol=0,atol=1e-6)
        for i in np.flatnonzero(hit&eligible):
            x,y=uv[i]
            a=packet[cam][y,x].astype(float)
            if not a.any():continue
            for j in np.flatnonzero(hit&seed&(np.abs(uv-uv[i]).sum(1)==1)):
                u,v=uv[j]
                b=packet[cam][v,u].astype(float)
                if b.any() and ((a-.5)/(b+.5)).max()<=((a+.5)/np.maximum(b-.5,1e-12)).min():
                    out[i]=True
                    break
    return out
