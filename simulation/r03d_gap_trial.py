"""Shadow evidence only. D05 uses D03 scene and instruction."""
from r03d_context import session_type
from r03_plan import predict
from r03d_task import run

class Gap(session_type()):
    @staticmethod
    def predict_path(xml,p,q,goal):
        return predict(xml,p,q,goal,locate=True,inspect_gap=True)
    @property
    def model_tools(self):
        tools=super().model_tools
        for t in tools:
            f=t['function']
            if f['name']=='preview_move':
                f['description']+=' Reports aperture between fingertip faces at goal. Palm overlap is a separate collision warning even when samples lie between fingertips. Neither predicts successful closure.'
        return tools

if __name__=='__main__':
    run('D03',agent=Gap)
