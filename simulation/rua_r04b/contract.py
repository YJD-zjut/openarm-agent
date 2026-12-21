from types import SimpleNamespace
from rua_r04b.decision import Policy
from rua_r04b.trial import Direct
from rua_g2.body import Bound
from model import make
for mode in ['change','ordinary']:
    p=Policy(mode)
    cfg,api,task,budget=p.setup()
    m=make(cfg)
    print(task,m.jnt_range[16:18],budget)
    assert m.jnt_qposadr[16:18].tolist()==[16,17]
    assert budget is None
    for count in (0,1):
        s=SimpleNamespace(ops=[None]*count)
        toolmap={t['function']['name']:t['function']['parameters'] for t in p.tools_for(s,api)}
        assert len(toolmap)==len(api)
        assert 'fit_wrist' in toolmap['prepare_grasp_preview']['properties']
        assert 'compare_views' in toolmap
        assert issubclass(p.sim_class,Bound)
        if mode=='ordinary':
            _,old,prompt,_=Direct(mode).setup()
            assert task==prompt and all(t['function']['name'] in toolmap for t in old)
