"""Read-only evidence acquisition. Same cameras and policy, no motion tools."""
import hashlib,json,subprocess,sys
from backend import put
from .context import Context,run,infer


class Locate(Context):
    def setup(self):
        cfg,api,_,budget=super().setup()
        prompt='不移动机器人。请判断绿色圆柱在胸部图像中位于红色方块的左侧还是右侧，并给出绿色圆柱顶面中心的Base坐标估计及依据。不确定的部分可以说明。'
        self.digest=hashlib.sha256(json.dumps([cfg,prompt],sort_keys=True).encode()).hexdigest()
        names={'get_robot_snapshot','inspect_scene','get_robot_state','sample_evidence','segment'}
        return cfg,[t for t in api if t['function']['name'] in names],prompt,budget

    def begin(self,s,h,e):
        put(s.run/'registration.json',dict(config_sha=self.digest,task=h[-1]['content'],
            code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
            model='Qwen3.5-4B 851bf6e8 greedy native21 query_tiles',budget='12 responses, 512 output, 16384 context',
            scoring='offline relation, object association and metric residual; no manipulation score'))
        return h


if __name__=='__main__':
    print(run(sys.argv[1],model=infer,experiment=Locate(sys.argv[2],'hold'),limit=512))
