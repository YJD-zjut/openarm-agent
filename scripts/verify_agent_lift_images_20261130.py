"""Read-only Agent comparison of before/after lift observations."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'external/openarm_agent'))
from openarm_agent.vlm import GPTBackend

def main():
 p=argparse.ArgumentParser();p.add_argument('--before',type=Path,required=True);p.add_argument('--after',type=Path,required=True);p.add_argument('--lift',type=Path,required=True);a=p.parse_args()
 paths=[a.before/'d415.jpg',a.after/'d415.jpg',a.before/'d435.jpg',a.after/'d435.jpg'];lift=json.load(open(a.lift/'lift_result.json'))
 prompt='''You are the OpenArm visual manipulation Agent evaluating the result of your earlier grasp decision followed by a user-authorized one-time 30mm base +Z lift. Images: 1 fixed D415 BEFORE lift after closure, 2 NEW fixed D415 AFTER lift, 3 moving wrist D435 BEFORE lift, 4 NEW wrist D435 AFTER lift. Evaluate whether the cube moved with the gripper and is visibly clear of the table. Camera motion changes wrist appearance; use fixed D415 comparison for world movement. A commanded robot lift or FK arrival is NOT proof the object lifted. If the bottom/table gap is occluded, preserve uncertainty. No operator success verdict is supplied. Gripper commands were unchanged during lift. Return JSON {"object_between_fingers":true/false/null,"object_lifted":true/false/null,"visible_table_gap":true/false/null,"result":"grasp_confirmed"/"grasp_failed"/"uncertain","next_skill":"verify"/"observe_global"/"observe_local"/"stop","evidence":[],"uncertainties":[],"reason":string}. This is assessment only; no motion or new closure is requested. EXECUTOR RESULT: '''+json.dumps(lift)
 b=GPTBackend();answer,_=b.complete(prompt,images=[p.read_bytes() for p in paths],max_tokens=1200)
 report={'answer':answer,'call':b.last_call,'prompt':prompt,'image_paths':[str(p) for p in paths],'hardware_commands':0};(a.after/'agent_lift_verification.json').write_text(json.dumps(report,indent=2,ensure_ascii=False));print(json.dumps(answer,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
