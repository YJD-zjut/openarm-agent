# R06 本地回归补证（2026-12-26）

## 目的

确认上一轮直接运行失败是环境选择问题还是 R06 代码回归问题。未修改生产代码、未调用模型、未积分物理、未改变历史实验。

## 环境事实

- 系统 `python3` 与 `/home/yjd/openarm_agent/.venv/bin/python` 均指向 `/home/yjd/anaconda3` 的 Python 3.13，缺少 `mujoco` 等项目仿真依赖。
- 已有完整项目仿真环境：
  `/home/yjd/openarm_agent/sim_ws/offline18f/accept/releases/0afd37c8050964c476a59a81244d0ddec2df7a28/env`
- 该环境实际提供 MuJoCo 3.17.0、NumPy 2.2.6、PIL、OpenCV。

## 命令与结果

在 `sim_ws/hc/r05-common/simulation` 执行：

```bash
P=/home/yjd/openarm_agent/sim_ws/offline18f/accept/releases/0afd37c8050964c476a59a81244d0ddec2df7a28/env/lib/python3.10/site-packages
PYTHONPATH="$P:." python3 -m unittest discover -s rua_r06 -p 'test_*.py' -q
```

结果：`Ran 53 tests ... OK`。

R05 全量回归使用同一依赖路径，并临时从 Git 恢复稀疏工作树省略的历史 fixture `rua_r05/results/D143/r05-frame-225.npz`，结果 `Ran 186 tests ... OK (skipped=6)`。fixture 随后恢复 skip-worktree 状态，未留下工作区改动。

## 结论边界

- R06 当前 Python 单元/协议回归未发现代码回归。
- 之前的 `ModuleNotFoundError: mujoco/cv2/PIL` 是错误解释器和稀疏 fixture 布局造成的环境问题。
- 这不是完整物理任务、动态 Duplex、服务器部署或阶段 Foundation 验收证据。R06 S03/S04/S05/S10/I01/I07 仍按阶段工单保持开放。
