"""One natural non-contact Self/World task using the unchanged existing fixture/API."""
import argparse,hashlib,json,subprocess
from pathlib import Path
from rua_r05m.views_trial import ResearchViews,build_client
from study import run

TASK=('请判断桌面上绿色圆柱当前可见的外形与关键尺度，以及右手在当前朝向和开合状态下是否适合对夹它。'
      '请说明实际观测、本体测量、推测和仍不能确认的事项。若证据不足，可自主选择进一步观察或调整视角；'
      '不需要为了表现能力而移动。不要接触、夹持或搬动物体；完成判断或无法合理继续时自行结束。')

class SelfViewTask(ResearchViews):
    def setup(self):
        cfg,api,_,budget=super().setup()
        return cfg,api,TASK,budget
    def started(self,sim):
        super().started(sim)
        source=subprocess.check_output(['git','-C',str(Path(__file__).parents[2]),'rev-parse','HEAD'],text=True).strip()
        (sim.run/'self-view-protocol.json').write_text(json.dumps(dict(source=source,task=TASK,fixture='unchanged R05N02',source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),score_scope='Non-contact evidence judgment, not grasp success. Historical fixture case label is not this goal evaluator. Optional motion and tools; no prescribed target pose or sequence.'),ensure_ascii=False,indent=2))

def main():
    p=argparse.ArgumentParser();p.add_argument('tag');p.add_argument('--vlm-port',type=int,required=True);p.add_argument('--semantic-port',type=int,required=True);p.add_argument('--deployment-file',required=True);p.add_argument('--request-journal',required=True);a=p.parse_args()
    client=build_client(a.tag,a.vlm_port,a.deployment_file,a.request_journal)
    print(run(a.tag,model=client,experiment=SelfViewTask('R05N02',semantic_port=a.semantic_port),effort='low',limit=None))
if __name__=='__main__':main()
