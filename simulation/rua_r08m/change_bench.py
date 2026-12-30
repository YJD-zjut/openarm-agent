"""Same nominal control, three fresh legal executions, no policy inference."""
from .bench import condition
from .change_reader import AfterReturn, Reader, Predicted


if __name__=='__main__':
    for cls in (Predicted,Reader,AfterReturn):
        assert cls.writes==Predicted.writes and cls.system==Predicted.system
        assert all(getattr(cls.sim_class,name) is getattr(Predicted.sim_class,name)
                   for name in ('step','_integrate','dispatch','release','place','latch_guard'))
        result=condition('paired',cls.sim_class,cls)
        print(cls.__name__,result,flush=True)
