"""Check one neutral observation-source wording change against actual A11 input."""
import hashlib
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from rua_r05m.views_trial import OptionalViews


def main(root):
    raw=(root/'0.request.json').read_bytes();wire=json.loads(raw)
    p=OptionalViews('change',semantic_port=0)
    cfg,tools,goal,budget=p.setup()
    before='后台默认不保存运动期原始帧。'
    after=('默认不自动订阅连续图像；控制器可能留下用于对准的稀疏快照，是否存在及时间以当前实际索引为准。'
           '已有快照与订阅流是不同来源，某类为空不代表另一类为空。')
    assert wire['messages'][0]['content'].count(before)==1
    assert p.system==wire['messages'][0]['content'].replace(before,after)
    assert cfg==json.loads((root/'config.json').read_bytes())
    assert goal==wire['messages'][1]['content']and budget is None
    assert p.tools_for(SimpleNamespace(ops=[]),tools)==wire['tools']
    result=dict(contributor='Monitor',baseline_run=root.name,baseline_wire_sha256=hashlib.sha256(raw).hexdigest(),
        before=before,after=after,all_other_system_text_unchanged=True,task_tools_config_budget_unchanged=True,
        model_calls=0,physical_integrations=0,
        scope='One source-scope description change only. No target/frame/time/value hint, recommended query, automatic observation or task sequence. Does not establish a causal or behavioral benefit.')
    (Path(os.environ['R04_OUTPUT'])/'audit.json').write_text(json.dumps(result,indent=2,ensure_ascii=False))
    print('actual A11 task/tools/config/budget retained;only neutral source-description wording changed')


if __name__=='__main__':main(Path(sys.argv[1]))
