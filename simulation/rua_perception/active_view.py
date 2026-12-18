"""OpenArm standalone view task. Only the physical experiment's noncontact subset."""
from rua_perception.embodied import Feedback, run, infer
from rua_perception.physical import put
import json


class ViewTask(Feedback):
    def setup(self):
        cfg,api,_,budget=super().setup()
        cfg['condition']='wrist-evidence-S04'
        # Contact-free task only. All relative motions and snapshot choices remain available.
        api=[t for t in api if t['function']['name'] not in
             ('place_on_support','prepare_grasp_preview','execute_grasp_attempt')]
        task=('在不接触物体或桌面的条件下，判断右腕相机是否能看清红色方块的顶面。'
              '如证据不足，可自主设法获得更清楚的腕部视图。根据实际腕图说明证据，不确定可停止。不要操作夹爪。')
        return cfg,api,task,budget

    def begin(self,sim,hist,ev):
        hist=super().begin(sim,hist,ev)
        path=sim.run/'registration.json'
        record=json.loads(path.read_text())
        record.update(scoring='Compare first and subsequent user-visible D435 evidence: raw image, '
                      'red top pixels and valid estimates, camera transform and achieved motion. '
                      'No motion requirement. Raw image takes precedence over detector.',
                      scope='serial noncontact S04 simulated sensor task. No grasp or gripper dispatch.')
        put(path,record)
        return hist

    def call(self,sim,n,a,ev):
        if n=='execute_robot_action' and a.get('action')!='move_relative':
            return dict(error='noncontact observation only; no gripper command',dispatched=False)
        return super().call(sim,n,a,ev)


if __name__=='__main__':
    folder=run('DM-active-S04',model=infer,experiment=ViewTask('S04'),limit=512)
    print(folder,flush=True)
