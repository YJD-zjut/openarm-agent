from r03c_velocity import Live,Body,pins,autonomous
from r03_plan import predict

class Localized(Live):
    @staticmethod
    def predict_path(xml,p,q,goal):
        return predict(xml,p,q,goal,locate=True)

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=3502,initial=0,r02_hand=True,r03=True,r02_family='root6'))
    try:
        s=Localized(b,'conditional')
        try:autonomous(s)
        finally:s.close()
    finally:b.close()
