"""Additional information need, no prescribed actions or sensor selection."""
from study import run
from rua_g2.service import Native
from rua_r04.live import Active


class Transfer(Active):
    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        prompt+=' 请同时说明搬运过程中物体相对手有没有滑动、有哪些看不清的时段，区分实际观测和推测。'
        return cfg,tools,prompt,budget


if __name__=='__main__':
    print(run('R04M-A03',model=Native(16384),experiment=Transfer('E02','place'),limit=None))
