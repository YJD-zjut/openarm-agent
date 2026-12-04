# OpenArm Agent Baseline V1

封存日期：2026-12-04

## 代码版本

- Git commit：`b82720e9c61de9f6332f9d3a33958a57eca6e3a3`（初始 Baseline 提交，补入本文件后会更新）
- Tag：`openarm_agent_baseline_v1_20261204`
- 当前阶段：Baseline V1；尚未创建 V2 开发分支

## 已具备能力

- Codex Harness + 独立 OpenArm GPT API Profile
- OpenArm MCP Adapter 与 RobotBridge 双相机 RGB-D 读取
- D415 全局、D435 腕部观测
- Skill Graph 查询、技能合法性校验和阶段回执
- RGB-D 抓取几何、原始/支撑约束候选
- MoveIt 路径规划与原有保护执行器
- Approach、Visual Align、Grasp、Lift 技能链路
- 隐藏右指的模型预测闭爪证据
- Lift 补偿目标有限多初值求解

## 当前验收状态

最新真实实验已完成观察位、接近、最终对准、闭爪和 Lift。Lift 执行成功，编码器 FK 上升约 106.19 mm；双相机 RGB 与 D415 深度支持物体离桌。D435 深度稀疏，尚未完成独立对应点定量验证。最近任务是在恢复后的同一会话中完成，不能作为无中断单指令验收。

## 未完成

- 完整 Pick-and-Place
- 放置后的视觉验证闭环
- Lift 与抓取成功的长期重复统计
- 当前手眼外参的独立精度核验

## 运行入口

```bash
codex --profile openarm
integrations/codex_openarm_mcp/bin/openarm-experiment --confirmed
```

真机动作须使用当前驱动反馈和新鲜观测，不能重放历史执行包。运行依赖包括 Ubuntu 22.04、ROS2 Humble、Python 3.12 MCP 虚拟环境，以及项目外的 `/home/yjd/openarm_ws` ROS 源码和构建环境。

## GitHub 排除项

日志、原始 RGB-D、数据集、模型权重、ROS build/install/log、虚拟环境、运行时回执和凭据不进入 Git。它们的本地位置与实验记录仍保留在工作区，需另行备份。

## 恢复 V1

```bash
git clone <私有仓库地址>
cd openarm-agent
git switch --detach openarm_agent_baseline_v1_20261204
git show --stat openarm_agent_baseline_v1_20261204
```
