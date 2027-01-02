from unittest import TestCase
import numpy as np
from model import half,axes
from .support_map import heightmap,describe,ORIGIN,PIXEL,BAND,cell
from .upstream.ravens_heightmap import get_heightmap
from .area import sample_points


class TestSupportMap(TestCase):
    def test_blank_flat_hand_and_near_edge(self):
        shape=tuple(np.rint(2*half[1::-1]/PIXEL).astype(int))
        h=np.full(shape,-np.inf)
        x,y=ORIGIN[:2].tolist()
        point=[[x,y,200]]
        a=describe(h,point,[.06,.08])
        self.assertEqual(a['rows'][0][3:],[0.,0,0,a['window_cells']])
        h[:]=0.
        b=describe(h,point,[.06,.08])
        self.assertGreater(b['rows'][0][3],300)
        self.assertEqual(b['rows'][0][4:],[a['window_cells'],0,0])
        j,i=cell([x,y])
        h[i,j]=BAND+.0001
        h[i+1,j]=-np.inf
        h[i-1,j]=BAND
        c=describe(h,point,[.06,.08])['rows'][0]
        self.assertEqual(c[3:],[0.,a['window_cells']-2,1,1])
        edge=ORIGIN+axes[:,0]*(half[0]-.0001)
        d=describe(h,[[*edge[:2],0]],[.06,.08])['rows'][0]
        self.assertGreater(d[-1],0)
        self.assertEqual(d[3],0.)

    def test_topmost_and_no_interpolation(self):
        xyz=np.array([[[0.,0.,.01],[0.,0.,.1],[0.,0.,.05]]])
        h,c=get_heightmap(xyz,np.uint8([[[1],[2],[3]]]),np.array([[-1,1],[-1,1],[0,1]]),.1)
        self.assertEqual(c[10,10,0],2)
        self.assertAlmostEqual(h[10,10],.1)
        K=np.diag([100.,100.,1.])
        pose=np.eye(4)
        pose[:3,:3]=axes@np.diag([1,-1,-1])
        pose[:3,3]=ORIGIN+axes@np.array([.001,.001,1])
        image=heightmap(np.array([[1.,0.,np.inf,np.nan,-1.]]),K,pose)
        self.assertEqual(np.isfinite(image).sum(),1)
        self.assertAlmostEqual(float(image[np.isfinite(image)][0]),0,places=5)
        K[0,0]=0
        with self.assertRaises(ValueError):heightmap(np.array([[1.]]),K,pose)

    def test_table_projection(self):
        for x,y in sample_points():
            j,i=cell([x,y])
            xy=(np.array([j,i])+.5)*PIXEL-half[:2]
            self.assertLess(np.linalg.norm((ORIGIN+axes[:,:2]@xy)[:2]-[x,y]),PIXEL)
        with self.assertRaises(ValueError):describe(np.zeros((3,5)),[],[.05,.07])
