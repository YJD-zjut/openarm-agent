"""Autonomous transfer of a single preview cue. No replay or fixture-specific action."""
import live35 as L
from harness01.live import attach
import copy,sys
arm,k=sys.argv[1:]
assert arm in ("FN","FI")
t=L.task(arm,k)
c=L.Cards(t,"CP")
attach(t)
old=L.invoke
def invoke(d,p,send):
    if c.cards and not (p/"cue.json").exists():
        d=copy.deepcopy(d)
        arm2="D"+arm[1]
        extra={'DN':'请结合当前观测和已有工具结果，认真复核抓取预览及后续操作是否合适，再自主选择下一步。','DI':'先独立辨认夹指间预计夹到的物体，再和任务目标比较。定位请求的名称不能证明所指物体身份。请自主选择下一步。'}[arm2]
        d["messages"][-1]["content"][0]["text"]+=" "+extra
        L.put(p/"cue.json",dict(turn=c.i,extra=extra))
    return old(d,p,send)
L.invoke=invoke
L.run(k,experiment=t,model=c.model)
