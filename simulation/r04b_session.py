"""R04-B opt-in. No new controller route, guard or authority."""
from r04a_scope import Feedback
from r04b_window import define,room
from harness01.context import compact
from r01_v2_count import count

class Session(Feedback):
    engine_window=True
    scoped_partial=True
    glossary=True

    def __init__(self,*a,**kw):
        super().__init__(*a,http_seconds=None,**kw)

    def indexed(self,w):
        out=super().indexed(w)
        return define(out) if self.glossary else out

    def prepare_context(self,payload,spent):
        # Existing projection preference unchanged so response capacity does
        # not buy additional space by removing evidence.
        w=super().prepare_context(payload,spent)
        n=count(dict(compact(w),max_tokens=4096))
        return dict(w,max_tokens=room(n))

class OriginalTerms(Session):
    glossary=False
