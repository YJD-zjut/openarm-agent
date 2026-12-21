from types import SimpleNamespace
from rua_r04b.trial import Direct, Temporal, Study
from rua_r04a.close_contract import close_schema
if __name__=='__main__':
    a=Study('ordinary')
    d=Direct('ordinary')
    assert a.setup()==d.setup() and a.system==d.system
    for n in (0,1):
        s=SimpleNamespace(ops=[None]*n)
        assert close_schema(a.tools_for(s,a.setup()[1]))==d.tools_for(s,d.setup()[1])
    p=Temporal('change')
    assert p.setup()==Temporal('constant').setup()==Temporal('other').setup()
    print(p.setup()[2],p.setup()[3])
