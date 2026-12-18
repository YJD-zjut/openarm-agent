"""D23. Task and physics unchanged. Carry sampled preview summaries across compression."""
from r03d_place import Place,Body,pins,trial,TASK
from r03d_plan_memory import annotate

class Remember(Place):
    def prepare_context(self,payload,spent):
        w=super().prepare_context(payload,spent)
        ms=w['messages']
        if len(ms)>2 and isinstance(ms[2].get('content'),str):
            ms[2]=dict(ms[2],content=annotate(ms[2]['content'],self.plans,self.snapshot))
        return w

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_anchor'))
    try:
        s=Remember(b,'conditional')
        try:trial(s,TASK,s.deadline)
        finally:s.close()
    finally:b.close()
