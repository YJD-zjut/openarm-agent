"""No simulation step. Nominal adapter boundary and upstream identity checks."""
from types import SimpleNamespace
import unittest
import numpy as np
from .ora_transit import Transfer,applies
from .upstream.ora import osc_transit,paths,route


class Airborne(unittest.TestCase):
    def setUp(self):
        self.s=dict(eef=np.array([.0,-.13,.15]),quat=[1.,0,0,0])
        self.goal=dict(xyz=[-.1,.15,.15],quat=[1.,0,0,0])
        self.facts=dict(opposed_recent=True,empty=False,supported=False)
        self.ctrl=SimpleNamespace(use_delta=True,input_min=-np.ones(6),input_max=np.ones(6),
            output_min=-np.r_[[.05]*3,[.5]*3],output_max=np.r_[[.05]*3,[.5]*3],
            kp=np.full(6,150.),kd=np.full(6,2*np.sqrt(150.)))

    def test_profile_never_applies_to_touch_or_open(self):
        def use(g,action='carry',f=None,pulse=False):
            return applies(g,action,f or self.facts,self.s,pulse)
        self.assertTrue(use(self.goal))
        self.assertFalse(use(self.goal,'move'))
        self.assertFalse(use(self.goal,pulse=True))
        self.assertFalse(use(self.goal,f=dict(self.facts,supported=True)))
        self.assertFalse(use(self.goal,f=dict(self.facts,opposed_recent=False)))
        self.assertFalse(use(dict(self.goal,xyz=[-.1,.15,.10])))
        for key in ('hold_steps','watch_pixel','until_support'):
            self.assertFalse(use(dict(self.goal,**{key:True})))

    def test_effort_rate_and_terminal_target(self):
        plan=Transfer(self.ctrl,self.s,self.goal,.05)
        path=plan.reference
        self.assertLess(path['ticks'],54)
        self.assertTrue(np.allclose(path['aims'][-1],plan.goal))
        self.assertLess(osc_transit.path_deviation([x[:3] for x in path['aims']]),1e-12)
        for j in range(55):
            u=plan.at(j,self.s)
            self.assertLessEqual(abs(u[:3]).max(),.53+1e-8)
            self.assertLessEqual(abs(u[3:]).max(),.35+1e-8)
        first=plan.at(0,self.s)
        self.assertAlmostEqual(first[0]/first[1],-.1/.28,places=5)
        self.assertAlmostEqual(first[2],0.)
        self.assertTrue(np.allclose(plan.at(54,dict(eef=np.array(self.goal['xyz']),
            quat=self.goal['quat'])),0.))

    def test_paced_descent(self):
        from r03d_support import pace
        goal=dict(self.goal,xyz=[.0,-.13,.02],until_support=True)
        for invalid in (self.goal,dict(goal,until_support=False),dict(goal,xyz=[0.,0.,.2]),
                        dict(goal,motion_criteria={})):
            with self.assertRaises(ValueError):
                Transfer(self.ctrl,self.s,invalid,.05,descent=True)
        t=Transfer(self.ctrl,self.s,goal,.05,descent=True)
        self.assertTrue(np.allclose(t.reference['aims'][-1],t.goal))
        self.assertLessEqual(t.binding['linear_m_s']*t.binding['lead_s'],.05*.24)
        for j in range(54):
            u=t.at(j,dict(self.s,eef=np.array([.05,-.10,.15])))
            self.assertLessEqual(abs(u[:3]).max(),.24+1e-8)
            self.assertTrue(np.allclose(pace(u[:3]),u[:3]))
            self.assertLessEqual(abs(u[3:]).max(),.35+1e-8)

    def test_real_controller_profile(self):
        from pathlib import Path
        import os,subprocess,sys
        env=Path(os.environ.get('OPENARM_SIM_ROOT',Path.home()/'openarm_agent'/'sim_ws'))/'v10/benchmark'
        if not env.is_dir():self.skipTest('local Panda installation required')
        if Path(sys.prefix).resolve()!=env.resolve():
            # The two MuJoCo environments also have incompatible NumPy ABIs.
            subprocess.run([str(env/'bin/python'),'-B','-m','unittest',self.id()],
                env=dict(os.environ,PYTHONPATH='.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor'),
                check=True,capture_output=True,timeout=30)
            return
        from .free_osc import body
        from robosuite.utils.binding_utils import MjSim
        from r01_b3 import backend
        from .episode_check import run_dir
        if not Path('runs/r08-jobs/R08SF253/log').is_file():
            self.skipTest('local Panda installation required')
        source=run_dir('SF253')/'source.xml'
        if not source.exists():self.skipTest('local Panda installation required')
        ctrl=backend(MjSim(body(source.read_bytes())),'OSC_POSE')
        t=Transfer(ctrl,self.s,self.goal,.05)
        self.assertTrue(t.binding['linear_m_s']>0)

    def test_incompatible_configuration(self):
        self.ctrl.kp[0]=180
        with self.assertRaisesRegex(ValueError,'profile'):
            Transfer(self.ctrl,self.s,self.goal,.05)

    def test_route_sources(self):
        start=[*self.s['eef'],*self.s['quat']]
        goal=[*self.goal['xyz'],*self.goal['quat']]
        path=paths.line(start,goal)
        self.assertEqual(route.choose('contact_approach',{'hand':path},staged_available=True),'staged')
        self.assertEqual(paths.line_grid(path)[-1],1)
