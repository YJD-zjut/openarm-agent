"""Real rejected histories, off-line. No response is submitted to a session."""
import json
from pathlib import Path
import tarfile
import unittest
from unittest.mock import patch
from rua_r07c.test_read_join import Candidate,session,choice
from rua_r08f.presentation import Presentation,GRIP
from rua_r08f.__main__ import main


class Joined(Presentation,Candidate):
    pass


def instance():
    s=session()
    s.__class__=Joined
    return s


class TestPresentation(unittest.TestCase):
    def test_history(self):
        for trial,turns in [('F008',(1,25,29)), ('F009',(14,))]:
            folder=Path(__file__).parent/trial
            path=folder/'evidence.tar.xz'
            root=json.loads((folder/'report.json').read_text())['cost']['run']
            with tarfile.open(path) as a:
                for t in turns:
                    c=json.load(a.extractfile(root+'/'+str(t)+'.response'))['choices'][0]
                    rows=[(x['id'],x['function']['name'],json.loads(x['function']['arguments']))
                          for x in c['message']['tool_calls']]
                    sn=next((dict(snapshot_id=v['snapshot_id']) for _,n,v in rows if n=='surface_point'),None)
                    s=instance()
                    old=super(Presentation,s).parse_calls(c,sn,spatial=True)
                    self.assertTrue(all(n=='invalid_batch' for _,n,_ in old))
                    self.assertEqual(s.parse_calls(c,sn,spatial=True),rows)
                    if sn:
                        self.assertEqual(s.parse_calls(c,dict(snapshot_id='stale'),spatial=True),old)
                tools=json.load(a.extractfile(root+'/1.wire'))['tools']
                class Base: model_tools=tools
                new=type('Probe',(Presentation,Base),{})().model_tools
                self.assertEqual([k['function']['parameters'] for k in tools],
                                 [k['function']['parameters'] for k in new])
                grip=lambda x: next(k['function']['description'] for k in x if k['function']['name']=='gripper')
                self.assertEqual(grip(new),GRIP)
                self.assertLess(len(grip(new)),len(grip(tools)))

    def test_no_write_or_lock_extension(self):
        def refused(s,tool,args):
            c=choice(('sensor_history',dict(step=1)),(tool,args))
            self.assertTrue(all(n=='invalid_batch' for _,n,_ in s.parse_calls(c,None,spatial=True)))
        for k in ('observe','move','maintain_pose','gripper','workspace','save_asset','surface_point'):
            refused(instance(),k,{})
        refused(instance(),'camera_state',{'bad':1})
        for k in ('unknown','diagnostic','readonly','inflight','seen'):
            s=instance()
            setattr(s.log if k=='inflight' else s,k,{'1'} if k=='seen' else True)
            refused(s,'camera_state',{})

    def test_launch(self):
        with patch('rua_r06.__main__.main') as p:
            main(['panda','--','--help'])
            p.assert_called_once_with(['panda','--','--help'])
        with self.assertRaises(SystemExit):
            main(['panda'])


class OfferControl(unittest.TestCase):
    def test_only_workspace_description(self):
        from .presentation import WorkspaceOffer
        baseline=[dict(function=dict(name=n,description='old',parameters={'p':1}))
                  for n in ('gripper','workspace','observe')]
        class Parent:
            model_tools=baseline
        class Offered(WorkspaceOffer,Parent):
            pass
        shown=Offered().model_tools
        self.assertEqual(baseline[1]['function']['description'],'old')
        self.assertIn('individual tools',shown[1]['function']['description'])
        self.assertTrue(shown[1]['function']['description'].endswith('old'))
        shown[1]['function']['description']='old'
        self.assertEqual(baseline,shown)


class ProgramPrompt(unittest.TestCase):
    def test_no_implicit_execution_or_carryover(self):
        from .presentation import ProgramMode
        class Base:
            diagnostic=readonly=unknown=False

            def prepare_context(self,payload,spent):
                return payload

        class Candidate(ProgramMode,Base):
            pass

        session=Candidate()
        base=dict(messages=[dict(role='system',content='sim'),dict(role='user',content='task')],
                  tools=[dict(function=dict(name=n)) for n in ['move','workspace','observe']])
        for i in range(2):
            view=session.prepare_context(base,0)
            self.assertIs(view['tools'],base['tools'])
            self.assertEqual(view['messages'][1:],base['messages'][1:])
            self.assertEqual(view['messages'][0]['content'],'sim'+session.guidance)
            self.assertEqual(base['messages'][0]['content'],'sim')
        for field in ('readonly','unknown','diagnostic'):
            setattr(session,field,True)
            self.assertIs(session.prepare_context(base,0),base)
            setattr(session,field,False)
        absent=dict(base,tools=base['tools'][:1])
        self.assertIs(session.prepare_context(absent,0),absent)
