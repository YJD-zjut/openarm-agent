# [Scientist][H] R04-I00 / 07 历史观测回取独立复核

科学家本机，2026-12-21 +08，监工原代码0cc6abc，共同f40c4cd。

两个原测试通过。观察订阅与停止可自主调用；历史原图按证据身份回取，像素和深度读取一致；历史状态不可作动作授权；停止后仍可回读；篡改哈希会拒绝；无动作operation且关节状态与测试初始化后相同。初始化含后端原有稳定积分，这不是新自主任务或主动取证实效。Panda彩色种子双相机仍歧义。

本机OpenArm环境3.17.0缺cv2。Panda解释器3.2.7和临时3.17.0均被已有Observer力审计的3.6.0契约拒绝。保留三次失败，保护未改。官方PyPI 3.6.0 cp310 wheel下载至/tmp/r04/mj360，原包SHA256 44b923861cade57044d21cb30f8da78460208cc3f3870f58d83651af35c5f063，解包仅加入独立进程sys.path。本机已安装环境未变。source.json含来源和公开散列。运行依旧使用benchmark解释器和原OpenArm资产。

```bash
export OPENARM_SIM_ROOT=/home/yjd/openarm_agent/sim_ws
export PYTHONPATH=.:..:../src:../deploy/monitor:../integrations/codex_openarm_mcp/src:rua_g2
cd /tmp/r04/int/simulation
/home/yjd/openarm_agent/sim_ws/v10/benchmark/bin/python - <<'PY'
import sys,unittest
sys.path.insert(0,'/tmp/r04/mj360/unpacked')
import mujoco
print('isolated wheel',mujoco.__version__)
unittest.main(module=None,argv=['','rua_r04.test_history'])
PY
```

实际解释器与环境前缀见interpreter.txt，后续复现须按自身资产根和环境路径调整。详见history-check4.log，原失败见其他日志。测试初始化生成runs/4cee3900757a4e4380130fcfe5e74f16，仅属本机接口自查原件；未以测试数代替实际在线能力。

增量复核5e2b991，共同5c7f696，原3.6.0隔离解释器下两个原测试再次通过。check_motion明确标出查询使用当前FK及旧图引用对派发是否有效；同物理状态下旧/新图只读结果和引用元数据区分，旧写仍拒绝。实际单例检查包含在test_observation_only内。测试输出history-monitor5e2b991.log。此为接线/只读回归，未核服务器长上下文测量，也不代表自主取证实效。
