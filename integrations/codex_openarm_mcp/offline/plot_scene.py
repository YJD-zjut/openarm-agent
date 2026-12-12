"""Plot measured samples and offline collision proposals in the same base frame."""
import json
from pathlib import Path
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root=Path(sys.argv[1])
data=np.load(root/'cloud.npz')
shadow=json.loads((root/'shadow.json').read_text())
fig,axes=plt.subplots(2,2,figsize=(12,8),layout='constrained')
fig.suptitle('OpenArm RUA   /   D415     •     12 Dec 2026     •     read-only sample',fontsize=16)
ax=axes[0,0]
ax.imshow(plt.imread(root/'live/d415.png'))
for name,color in [('chest','#ffdd55'),('mouse','#17dcb7'),('laptop','#7bb6ff')]:
    ax.contour(plt.imread(root/(name+'_mask.png')),levels=[.5],colors=[color],linewidths=1.6)
ax.set(title='CLIPSeg   /   largest component per prompt',xlabel='u (px)',ylabel='v (px)')
points=data['points'].reshape(-1,3)
colors=data['colors'].reshape(-1,3)/255
mask=data['mask'].ravel().astype(bool)
ax=axes[0,1]
ax.scatter(points[:,1],points[:,0],c=colors,s=.4)
ax.scatter(points[mask,1],points[mask,0],c='#cf412d',s=1)
ax.set(xlim=(.4,-.4),ylim=(0,.72),title='Visible cloud   /   base frame',xlabel='Y (m)',ylabel='X (m)')
ax=axes[1,0]
heights=np.ma.masked_invalid(data['height'])
img=ax.imshow(heights*1000,origin='lower',extent=(-1,1,-1,1),vmin=-10,vmax=60,cmap='viridis')
ax.set(title='Peak height   /   white cells unknown',xlabel='Plane axis 1 (m)',ylabel='Plane axis 2 (m)',xlim=(-.45,.45),ylim=(-.38,.38))
fig.colorbar(img,ax=ax,label='Height (mm)')
ax=axes[1,1]
ax.scatter(points[:,1],points[:,2],c=colors,s=2)
center=np.array(shadow['box_center_m'])
dims=np.array(shadow['box_dimensions_m'])
ax.add_patch(Rectangle((center-dims/2)[1:],*dims[1:],fill=False,color='#d83727',lw=2,label='Visible AABB'))
res=shadow['residual_voxel_m']
for i,c in enumerate(shadow['residual_centers_m']):
    ax.add_patch(Rectangle((np.array(c)-res/2)[1:],res,res,fc='#ea9b28',alpha=.45,label='Residual voxel' if i==0 else None))
ax.set(xlim=(.05,-.2),ylim=(.28,.45),title='Shadow proposal   /   Y–Z projection',xlabel='Y (m)',ylabel='Z (m)')
ax.legend(loc='upper left',fontsize=8)
for ax in axes.flat:
    ax.set_aspect('equal',adjustable='box')
    ax.spines[['right','top']].set_visible(False)
fig.savefig(root/'scene.png',dpi=150)
