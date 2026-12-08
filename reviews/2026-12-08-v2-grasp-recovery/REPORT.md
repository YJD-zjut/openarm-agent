# 2026-12-08 V2 抓取、恢复与抬升实验

## 结果与边界

本次真实执行完成 Approach、恢复后的 Visual Align、Grasp 和 Lift。最终 Lift 到位误差 **1.8379 mm、0.3894°**，保护故障为空。Agent 根据固定 D415 前后图像及深度、腕部 D435 图像判断方块已被抓起；独立对应特征定量验证为 **uncertain**。没有将机器人 FK 位移或闭爪停滞当作独立物体运动真值。

**这是包含代码修改、保护中断、外部保持参考核对和人工批准的开发调试实验，不是单指令无干预性能基准。** 本资料整理期间没有启动机器人、改变控制程序或开展新实验。

## 版本

- 执行分支：`feature/continuous-grasp-v2`。
- 最终 Lift 代码版本：[`f8a1b4652f8de3e4136e761b669bca4a3862c422`](https://github.com/YJD-zjut/openarm-agent/commit/f8a1b4652f8de3e4136e761b669bca4a3862c422)。这是实验代码版本，不是本资料分支的提交号。
- 中途版本：`ee008b0` 修复旧附着恢复覆盖当前 revision；`9ddfc32` 根据操作者批准将位置窗口速度停止上限从 0.18 改为 0.20 rad/s。
- `f8a1b46` 根据操作者永久批准，仅允许方块—桌面初始离桌的物理样本相对初始名义参考额外穿透 0.10 mm。名义路径仍不得加深、必须离桌且不重入；其他碰撞对象和全局 ACM 不变。
- V1 Tag `openarm_agent_baseline_v1_20261204` 保留，未重写历史。

## 时间和性能

以下为原生 Codex 新会话从 16:46:48.696 到 18:20:45.854（北京时间）的记录，**不含此前 16:40 左右旧会话停止调用工具的排障**。

|范围/指标|实测|
|---|---:|
|首条任务至最终回复墙钟|5637.158 秒，约 93 分 57 秒|
|有起止记录的三个运行 turn 累计|1575.471 秒，约 26 分 15 秒|
|其余会话间隔|4061.687 秒；包含暂停、开发和用户交互，不能全算为人工等待或模型推理|
|MCP 调用|29 次|
|MCP 调用自身累计|46.112 秒；异步任务后台耗时不包含在内|
|模型 usage 事件|40 次；不等于已核实的 HTTP 请求次数|
|累计输入 Token|7,840,506|
|其中缓存输入 Token|5,974,656，属于输入的子集|
|输出 Token|4,741|
|纯模型推理时间、逐 HTTP 请求延迟、费用|无法确定|

### 三段会话时间线

|北京时间|范围|耗时|结果|
|---|---|---:|---|
|16:46:48.696—17:01:24.287|新观测、候选、Approach、自动进入 Visual Align、保护中断及恢复排查|875.594 秒|通过 V2 自动跨越 Approach→Visual Align；J4 速度窗口保护中止；此 turn 后被外部中断以提交新证据|
|17:01:24.297—17:09:27.319|保持参考核对后的恢复对准、闭爪、第一次 Lift 准备|483.022 秒|对准和闭爪成功；Lift 碰撞检查拒绝，未抬升|
|18:17:09.000—18:20:45.854|永久支撑容差修改后的新 Lift 准备、执行和最终视觉审阅|216.855 秒|Lift 成功；Agent 判断物体已抓起；独立验证 uncertain|

最后一个 Lift：初始准备 **24.658 秒**，后台执行 **66.367 秒**。编排器内部约 `3e-7` 秒的 prepare 字段不包含 initial preparation，不能据此宣称准备几乎零耗时。记录见 [最终 attempt](attempts/ea7ce76d1c494c24822fdad572910001.json)。

异步 `execute_grasp_attempt` 很快返回，后台执行期间依靠状态查询。因此 46.112 秒 MCP 自身累计不能与旧同步 prepare/execute 实验的 MCP 累计直接比较，也不能用总时间减去它来计算模型推理时间。

## 真实动作和阻塞

|技能/检查|证据|结果|
|---|---|---|
|Approach|[执行回执](execution/new_hanging_opening_1796719924409639312/execution/result.json)|到位 1.3601 mm、0.2904°|
|首次 Visual Align|[中断回执](execution/continuation_6ec24bff716c4316b3a7f45ed3f7fe13/execution/result.json)|发生部分实际运动；J4 位置窗口速度上界约 0.18205 rad/s，触及当时 0.18 停止线|
|无运动保持参考核对|[核对记录](recovery/reference_reconciliation.json)|原被动 capture 验证七轴当前 CAN 命令编码与中断末条实发目标一致、反馈稳定；零运动指令；没有宣布到达成功|
|恢复 Visual Align|[执行回执](execution/continuation_1256d03553174b36ae0b848a1b1c77bd/execution/result.json)|新包到位 1.6180 mm、0.3404°；无故障|
|Grasp|[执行回执](execution/continuation_8b9f1d90106c42c89af1b7352bc99aa0/execution/result.json)|实测滑块约 43.85→26.45 mm，contact_candidate；不是已验证力控制或独立抓取成功|
|第一次 Lift 准备|[拒绝记录](attempts/b98b356cc37a44529329933061efe014.json)|方块—桌面模型初始间隙 −8.06996 mm，实测样本 −8.12333 mm，额外约 0.05338 mm；无抬升指令|
|新 Lift|[执行回执](execution/continuation_568a774b1ac84e5f8506dbc26a4ad7c6/execution/result.json)|原检查及新批准容差下成功；1.8379 mm、0.3894°；guard_fault=null|

`motion.csv` 保留原始数值。Approach、首次中断对准、恢复对准、Lift 的 CSV 时轴跨度分别约 15.980、6.180、16.000、32.000 秒，可能包含初始化/保持阶段，不等于纯机械臂运动总时长。Approach 的 JTC 段也不能仅凭该 CSV 推断完整运动时间。

## 视觉和验证

- [抬升前 D415](visual/snapshots/8fdaa33c05fb40d09366cc99bf5e8b3f/d415.rgb.jpg)、[抬升前 D435](visual/snapshots/8fdaa33c05fb40d09366cc99bf5e8b3f/d435.rgb.jpg)。对应原始深度保存在同目录 `*.depth.f32.zlib`，保留原始深度语义，不能当作已完成全部修正的彩色相机 Z。
- [抬升后 D415](visual/after_lift/d415.jpg)、[抬升后 D435](visual/after_lift/d435.jpg)。这两张 JPEG 解码自最终 attempt 原始 ImageContent，未修改像素。
- D415 红色表面深度中位数约 0.527→0.441 m，是相机可见表面证据，不是独立对应点三维位移。
- D435 抬升后仍见方块贴近可见夹指；隐藏侧夹指为模型预测，不能标为实际观察接触。
- [独立验证原结果](verification/lift_verification.json) 为 uncertain；双相机不是严格同步。
- [抬升后元数据](verification/post_lift_snapshot_metadata.json) 保留 revision、时间戳、数据来源及配对关系。抬升后整幅原始深度未独立落盘，不能用其他时刻的数据补齐；现有数值证据保存在验证结果中。
- 当前记录没有独立操作者成功真值。最终 Agent 结论不是独立标注。

## 自主性和效率结论

本次真实使用了 V2 连续入口，Approach 成功后程序自动进入 Visual Align。其后发生保护中断，外部开发会话执行被动保持参考核对；操作者批准速度上限调整，并批准永久支撑样本容差。恢复对准使用单技能执行，闭爪和抬升再通过 V2 入口进行，不能宣称四阶段无干预一次完成。

本会话 4 次 `execute_grasp_attempt`、1 次 `execute_skill`；完整顺序和参数见 [call_sequence.json](mcp/call_sequence.json)，耗时见 [calls.csv](mcp/calls.csv)。模型等待、重复恢复准备和开发暂停仍明显存在，现有记录不支持纯推理耗时或整体加速百分比。

## 文件索引与脱敏

- [Codex 调用原始事件脱敏副本](codex/codex_events.sanitized.jsonl)：保留真实调用、返回、用户/助手公开消息、生命周期和用量事件；排除系统/开发配置、加密推理和嵌入式大二进制。原日志若已截断，该限制原样保留。
- [实际提示和助手回复](codex/prompts_and_messages.json)、[用量](codex/usage.json)、[性能汇总](performance/metrics.json)。
- [MCP 原始结果脱敏副本](mcp/results.sanitized.jsonl)。
- `execution/`：关键 bundle、候选/阶段定义、回执、原始 motion.csv 及碰撞走廊证据。导出的 JSON 已脱敏，其文件哈希可能不同于原文件；原签名字段仅用于追溯，不代表可执行包。
- [来源与哈希](publication/source_manifest.json)、[公开审查](publication/PUBLICATION_REVIEW.md)。本资料不可用于直接执行机器人动作。

原始日志、凭据、机器人工作区和运行缓存均保留在原位置，未修改。没有 ZIP、ROS2 构建目录、模型权重或原始 CAN 海量日志。
