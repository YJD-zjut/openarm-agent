# R07S207 · transient-history autonomous trial

- 固定提交：de5dbaec（独立新编号；实际运行前绑定）
- 任务：短暂信号可能在后续当前观测中消失，要求模型自行选择当前或历史证据，不提供查询工具或正确方向。
- 主模型：Qwen4 35B，latest-live，history-gallery 可选，R07W。

## 事实

- 模型共发出 80 次请求，生成 46,371 tokens，总计 1,319,166 tokens；控制轨迹已产生 682 个仿真步的当前记录。
- 模型确实自主调用了多次 `past_view`，但 `history.json` 中 `queries=[]`，没有调用 `sensor_history` / 历史图集。
- 所有已核接触反馈均为 `empty=true`、`opposed_recent=false`，没有形成有效持物。一次闭爪 gap 0.004 m，但未检测到有效指部接触。
- 多次运动返回 `partial`，终态一次未知回执包含 unexpected contact / inconsistent evidence。该未知状态未重放，任务终止。
- 模型最终明确报告未抓取、未搬运，并保留未知回执不确定性。

## 结论边界

本轮证明模型会主动回看部分过去的状态/回执，但没有证明它能发现或使用缺失的历史视觉证据，也没有证明历史取证机制改变了行动。失败同时包含抓取定位/运动残差/未知回执等执行因素，不能归因于历史能力缺陷。该负结果保留为真实闭环失败，不进入认知负监督。
