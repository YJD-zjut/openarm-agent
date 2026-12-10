# 上下文与模型消耗：可证实范围

数据来源为两轮token_usage_record逐响应用量；同日志event_msg.token_count是另一表示，**不能重复累加**。代码：[audit_evidence.py](audit_evidence.py)。结果：[TRACE_AUDIT.json](evidence/TRACE_AUDIT.json)、[原会话结构计量](evidence/SESSION_STRUCTURE.json)。字节数不换算Token，不推断API延时。

| 指标 | 失败轮F | 成功续跑轮S |
|---|---:|---:|
| MCP调用 |28|30|
| 模型用量事件 |28|34|
| 累计输入（含cache） |6,426,091|7,856,596|
| 缓存输入 |5,841,024|7,094,144|
| 未缓存输入 |585,067|762,452|
| 输出（按原usage字段） |12,670|10,595|
| reasoning_output单列 |7,306|5,740|
| 单响应输入min/max |85,793 / 326,960|95,566 / 365,473|
| 第一次响应输入 |85,793|151,866|

累计输入是逐次重复读取上下文的总量，不是一次785万上下文；cached也不是免费或没有延时。实际模型推理耗时/API逐请求延时未记录，事件不是API重试证明。不能把非MCP时间当模型推理。

## 已测结构与未能归因的部分

- 成功轮原始session base_instructions JSON序列化26,256字节。additional_tools有4个namespace：functions309,034、clock554、collaboration6,222、mcp__cua_repl6,733字节，合计322,543；这是**整体运行时**，不全是OpenArm。实际工具说明被tokenizer/封装怎样计费、哪些始终进入每次请求，未获得API请求体，不能归因成具体Token比例。
- 源码本地AGENTS.md含历史现场状态、重复流程指令、长期约束与当前任务说明；旧物理状态明确不得作为当前状态。它可影响任务行为，但本轮没有证明它占785万的多少；不把维护文档长等同模型推理差。
- 成功轮完整模型侧custom/function工具输出含275,424字节文本，14个image blocks、14个不同编码hash、0个文本块含data:image/。未看到把图像Base64当input_text再次发送的证据。原始McpToolCall事件中嵌套JSON包含Base64是**日志表示**，不直接证明API文本重复。
- filtered trace只包含10个图像块，因为functions.wait完成的4个图像在原始function_call_output；本轮另读取原会话做纯结构计量，未复制敏感内容。用sanitized trace alone算图像数量会漏记。两个层次的计量范围在JSON里分别标注。
- 相同编码图像重复数0，仅证明未原样重发，不能证明相邻帧没有冗余；必要的动作后新图像不可删。保留历史视觉对比的价值，按需取full snapshot。
- 成功轮原会话未发现context_compacted/compacted事件；不能凭历史别轮76秒压缩推定本轮压缩耗时。模型内部上下文策略与请求实际内容未测。

## 已经存在的优化，不能重复报功

[integrations/codex_openarm_mcp/src/openarm_mcp/server.py:53](../../integrations/codex_openarm_mcp/src/openarm_mcp/server.py#L53)只发送简短text路由标志+一次structuredContent，并保留ImageContent。ObservationTools decision仅当前两图、资源链接和关键证据；full仍可取历史图/完整报告。prepare_preview删去重复geometry candidates、最终输出省key_tcp_poses；完整几何留本地。execute成功仅保留关键receipt、post_observation、next_skill_context及验证证据。SnapshotStore缓存、同输入preview缓存已存在。

## 真实残余成本

1. 接口错误引起多次高上下文请求：F/S call3—14（原编号）多次恢复语义未聚焦；这可以减少**无效**推理，不应削弱视觉/策略推理。
2. 每个工具重复大段执行规则（当前所有组件说明共19,728字符左右；Schema另计），同时AGENTS/launcher重复说明。应先统一职责和简洁契约，保留详细按需文档；本轮仅修正具体字段描述，未大改运行提示词。
3. snapshot默认full但正常prompt要求decision，风险是模型遗漏；改变默认视觉语义需负责人决策。不能为了Token删掉必要图像、时间戳、模型预测/实际反馈区别。
4. status已支持0..120s有界等待，8次轮询中包含多个真实失败与新attempt，不能全部算无意义轮询。查询ID误抄1次是确定浪费。
5. 数据中的get_available_skills常带目标评估，是写入snapshot-bound task context；不能将5次一律视为重复只读图查询。

本轮不声称Token或真机耗时已经下降。需要固定新commit对照测量API/用量事件、错误次数、模型介入原因、实际动作间隔，并保持高层判断自由。
