"""Isolated model-selected actions. No evaluator, macro scheduling or recovery hints."""
import sys
from backend import put
from r04a_arguments import ArgumentFeedback
from rua_g2.service import Native
from rua_r04.autonomous_stream import Event
from rua_r04a.region_history import RegionHistory
from study import run


class Service(Native):
    def request(self,method,path,value=None):
        r=super().request(method,path,value)
        if method=='GET' and r['worker'].get('argument_feedback') is not True:
            raise ValueError('feedback parser not registered')
        return r


class Study(ArgumentFeedback,RegionHistory):
    sim_class=Event
    def __init__(self,condition):
        if condition not in ('change','constant','other','ordinary'):
            raise ValueError(condition)
        self.condition=condition
        super().__init__('E02' if condition=='ordinary' else 'E05','hold' if condition=='ordinary' else 'place')

    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        if self.condition!='ordinary':
            prompt+=' 同时，请判断旁边蓝色方块在操作期间有没有短暂变色。报告实际观测时段与证据，未观察的部分保留未知。'
        return cfg,tools,prompt,budget

    def started(self,s):
        s.optical_geom='block0' if self.condition=='other' else 'block1'
        s.optical_change=self.condition in ('change','other')
        put(s.run/'intervention.json',dict(condition=self.condition,active=s.optical_change,
                geom=s.optical_geom,interval_s=[1.5,4.],source='render material, offline only'))


if __name__=='__main__':
    tag,condition,gpu=sys.argv[1:]
    thinking=gpu!='3'
    print(run(tag,model=Service(262144,port=18440+int(gpu),thinking=thinking,timeout=None),
              experiment=Study(condition),effort='high' if thinking else 'low',limit=None))
