# RUA V2.5-A — Lean interface

基线 `3e17b3b53900a4d4b7dd768ebe202f2a2613d106` 保持在Git历史，真机对照尚未开展。现场没有本轮运动授权；本轮没有机器人连接、服务重启、运动、阈值或控制参数更改。V2.5-B另行提交。

## 实际变化

- AttemptJobs沿用active lock、原结果及原显式32hex身份。省略attempt_id时提交/查询当前唯一操作；查询无需抄ID。
- 一个新动作必须明确 `after_operation=<返回的operation_number>`。例如第一次返回1，视觉判断后以after_operation=1继续下一实际阶段。再次提交after_operation=1，无论参数相同与否，都只返回已保存的第2个操作，不创建第3个。
- `current.json`仅是当前结果指针；不可变attempt记录保存operation_number及after_operation。不是按动作参数猜重复。启动响应丢失、重启后查询、并发进程和写入中断均不自动重播。active lock仍优先；owner丢失报告unknown。未知结果不自动开始后继。
- 显式attempt_id保持原行为，历史查询仍可用。不新增调度进程/服务。
- prepare_grasp_preview / prepare_skill_execution / execute_grasp_attempt接受可选task_observation：task_goal及每相机target_assessments（target_visible、reason）。Agent给出本帧判断，程序绑定同一snapshot的精确revision并调用原SkillReader；不会跨图继承旧真值。
- RunContext记录本帧生成的preview；唯一时自动绑定，多个preview要求显式选择，不猜目标/策略。snapshot、parent/revisions原有自动关联保留。
- snapshot默认decision，保留当前双图、深度链接、状态、关键证据和不确定性。full和指定历史snapshot仍可读。
- 工具描述集中为简短契约，保留image(block)及一次structuredContent转发。finished结果在重复提交和查询时均按原ImageContent返回，不把持久结果中的Base64塞回structured文本。

## 简短调用例

```json
{"skill":"approach","search_scope":"task","task_constraints":{"face_pairs":["major","minor"]},"assessment":{"target_still_applicable":true,"reason":"当前图像证据"},"task_observation":{"task_goal":"抓起红块并抬离桌面","target_assessments":{"d435":{"target_visible":true,"reason":"当前腕部图像看到目标"}}}}
```

这里true只是契约示例，运行时必须由Agent审图得出。ROI及几何必须已存在；不能用此例假定目标。模型需要时仍能指定snapshot/preview/parent。

查询 `get_grasp_attempt_status({})`。新的实际操作明确传after_operation，不以“同样参数”代表重试或新操作。省略after_operation的重复提交永远只是当前结果，不会自动重复抓取。

## 验证

测试见TEST_RESULTS.txt；覆盖原生产MCP dispatcher、自动身份/显式后继、重启/响应丢失/未知owner/跨进程排他、上下文无跨帧继承、preview歧义、原抓取与观测回归。使用mock/stub及封存RGB-D，无真机验证。完整Schema在SCHEMAS.json。

首次运行曾发现精简说明缺少测试要求的image(block)明确用法，已补回并重新回归；没有移除图像转发契约或修改测试要求来掩盖问题。

## 待现场的基线对照

固定旧commit与本提交，保持模型low、硬件、场景和参数相同，各1—2轮普通自然语言抓取；从真实观察位回执开始计时。分别记录ROI/face_pairs/错误反馈、ID错误、上下文登记调用、真正物体结果、人工干预及启动排障。不可将离线描述长度减少换算为Token或真机加速。

使用原launcher，必须现场确认后启动新MCP加载固定版本。当前没有新实验，实验数据仓库没有新实验Commit。
