# A+ 运行方式与开发状态

机器人当前已关机。本轮没有启动机器人，也没有真机或 GPT/API 验收。

## 现场准备完成后

保留原有启动检查，确认新驱动、实际关节/夹爪反馈、双相机、桌面/支架模型正常。旧实验的状态、轨迹和执行包不能用于新启动。

现场确认后，在项目目录执行：

```bash
integrations/codex_openarm_mcp/bin/openarm-experiment --confirmed
```

此脚本不启动硬件；它在持久 tmux 的原生 OpenArm Codex 会话中，通过本次 CLI 参数启用已有执行工具、禁用 shell 工具。普通 `codex`、`codex --profile openarm` 和磁盘配置保持不变。退出/重连会话不会产生自动硬件动作。主机注销/重启不在会话持久性保证范围。

在该会话输入一次：

> 抓取桌面上的红色方块并抬升，确认抓取是否成功。

Codex 自身选择目标、双相机 ROI、策略、候选、技能及异常处理；程序负责引用关联、几何、规划与执行回执。不调用旧 GPTBackend，不需要外部开发会话逐步指挥。这个运行方式尚待现场端到端验收，不能宣称已经一条指令抓取成功。

## 简化引用

- 可省略 snapshot_id：使用本 MCP 进程缓存中最后捕获的 Snapshot，不刷新时间、不伪装新鲜。
- 可省略 assessment revisions：从指定 Snapshot 精确关联；现有新鲜度/执行检查保持。
- approach 仍需模型选择候选，candidate_ids 可按偏好批量提交；唯一共同前缀可推导 preview_id。
- parent bundle 由现有实际执行回执解析。
- execute_skill 可省略 bundle_id：仅使用本 MCP 进程最后准备的同名技能执行包。执行返回后移除此默认引用，不重试已消费包。
- 准备工具仍要求真实视觉 assessment；不会自动补 readiness、grasp_confirmed 或 target_still_applicable=true。
- unknown 返回无运动证据复核，Agent 应读取反馈、补证再决定；contradicted 需重新准备。不是自动放行。
- 执行成功返回 post_motion_observation，下一步优先复用；运动后原轨迹不可自动复用。
- 同一 Snapshot、ROI、策略及生成器版本复用几何预览。缓存不是规划/执行许可。
- 私有 check_grasp_plan 不是正常执行前的强制步骤；宿主不可用后，本进程不反复重试它。生产 prepare_skill_execution 仍独立工作。

## 抬升验证

正常 lift 成功回执附带 lift_verification_evidence。它引用本次准备前与执行后的 Snapshot，计算固定 D415 对应特征的原始深度修正后 3D 位移、桌面参考变化；保留双相机原始时间戳、来源和局限。数学函数来自 11/30 验证脚本，不使用历史抓取坐标、轨迹或历史结论。

该模块提供证据，初始结果保持 uncertain；同会话 Codex 结合图像、匹配质量、深度、实际反馈作最终 grasp_confirmed/grasp_failed/uncertain 判断。无有效证据时明确缺失，不强制成功。腕部相机位移不能直接当世界物体位移。

## 计时与待验收

runtime/task_logs/*.jsonl 按 MCP 进程记录工具起止、耗时、同参数重复数、预览是否复用和可用的 producer 耗时。task_id 当前是进程关联 ID；一个进程内多条独立用户任务需按原生会话记录分段。它不是完整任务调度或 API 计费系统。

GPT 请求次数、Token、模型推理时间仍须从原生 Codex/中转站真实日志取得。MCP 日志明确标记这些值未知，不从工具数量推测。正常任务墙钟时间、人工介入、MoveIt/真实运动分解仍需现场运行结合执行器日志统计。

原始 AGENTS 历史保存在 docs/openarm_history/AGENTS_before_Aplus_20261203_133343.md；新运行规则只保留当前必要内容。控制器、MIT、标定、原有碰撞规则和封存基线未在本轮修改。
