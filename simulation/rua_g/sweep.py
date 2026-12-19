"""Replay synthetic payload counterexamples against the opt-in continuous scan."""
import runpy
from pathlib import Path
if not __debug__:raise RuntimeError('enable assertions')
source=runpy.run_path(str(Path(__file__).with_name('routes.py')))
from tempfile import TemporaryDirectory
from unittest.mock import patch
import r03g_delegate as g
import numpy as np
with TemporaryDirectory() as temp:
    xml=Path(temp)/'rig.xml'
    source['rig'](xml)
    def clear(points,extent):
        with patch.object(g,'visible_clouds',return_value={'sensor':np.array(points)}):
            r=g.scan(xml,source['data'],[np.zeros(7),np.r_[.04,np.zeros(6)]],
                     source['lo'],np.array([extent,.01,.01]),0.,continuous=True)
        print('continuous',r['observed'],r['excluded'],extent,r['rows'][-1]['swept'],r['clear'])
        return r['clear']
    assert not clear([[.02,0,.15]],.01)
    assert not clear([[.04,0,.15]],.08)
    pair=[[.04,0,.15],[.5,0,.2]]
    assert not clear(pair,.01)
    assert clear(pair,.08)
