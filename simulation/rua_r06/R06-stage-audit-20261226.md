# R06 阶段审计（2026-12-26）

## 已有可核验证据

| 门 | 当前证据 | 结论 |
|---|---|---|
| 基础协议/生命周期回归 | `run_regression.py --suite r06`，60/60 | 通过 |
| 旧版兼容回归 | R05 186 项、6 项跳过，稀疏 fixture 临时恢复后通过 | 通过，依赖 fixture 恢复 |
| 运动中读/后继普通运动 | D001/D002 原件及零积分回归 | 开发者接线和后继路径有证据，非自主 Duplex 收益 |
| 单目标自主搬放 | E01/E02 | 有限正例，非动态纠错/跨布局结论 |
| 多目标自主任务 | S011、S012、S013 | 中间抓取/提离/搬运有证据，部分末次释放仍 unknown |
| 经验索引 | I06 | 可追溯交接，未获得训练监督资格或能力收益 |

## 仍未达到 Foundation V1.0 的门

- S03/S04/S05 的完整共同入口自主后继与动态干预收益尚未形成可独立归因的自然任务证据。
- S10 多目标连续任务最终完成判断仍受 unknown 释放尾段限制。
- I01 长程、完整第二副本和异常恢复对账未收束。学校/服务器部分按 Owner 安排延期至下周。
- I07 仍是 readiness 审计，不能以单元测试、开发者前缀或中间物理正例代替阶段验收。
- M07 区域证据包的 manifest 与 Git 实际文件不一致，不能用于生产接入或训练监督。

## 环境复现要求

必须使用项目已验证仿真依赖目录，不能直接使用系统 Python 或桌面 `.venv`。推荐入口：

```bash
PYTHONPATH="$R06_SIM_SITE:$PWD:$PWD/.." \
  python3 rua_r06/run_regression.py --suite both
```

其中 `R06_SIM_SITE` 应指向含 MuJoCo、NumPy、PIL 和 OpenCV 的项目环境 `site-packages`。缺失依赖时脚本会拒绝报告代码失败。

## 阶段判断

本轮已形成可靠的基础设施和多项局部物理正例，但尚未满足 Foundation V1.0 的完整阶段收束条件。应保留 S03/S04/S05/S10/I01/I07 开放状态，避免将本地回归通过夸大为完整科研验收。

## 2026-12-26 增量核验

- 项目 Panda benchmark Python 3.10.12、MuJoCo 3.2.7、NumPy 1.26.4、OpenCV 4.11.0 下，`PYTHONPATH="$PWD:$PWD/.." python -m rua_r06.run_regression --suite r06` 为 **60/60**，`--suite both` 中 R05 为 **186 项通过、6 项跳过**。
- 60项包含动态试次只读审计及其归因边界测试。S007 的 renderer change 从独立 `clock.jsonl` 正确读出，S009 的 unknown 仍被隔离。
- 无模型调用、物理积分、历史成绩改写或运行时权限变化。上述回归仍不关闭 Foundation V1.0 的开放门。
