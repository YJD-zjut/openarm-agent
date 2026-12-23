# [Scientist][H] D160 连续任务历史索引

原始 S029 运行时已启用 --goal-header 和 --task-boundaries。前者在第43轮保留蓝块任务和上一黄盒任务，后者只对更短的 Historical directory only 分页生效。r03_context.shrink 的 Historical references 压缩摘要只抄 assistant 和 tool，省去用户交接行，故有动作边界但缺任务转交索引。原第43轮显示17条历史身体边界，8条在新请求之前、9条在之后。不能把这17条都当成当前任务决策或据此指认模型错误。

r01_a11._trial_loop 在追加旧答复和新任务之前发 research_followup。Session 保存该时刻的历史长度。D160 只在原 --task-boundaries 开启、事件及当前目标标题与原用户记录吻合、原交接已压缩、模板仍有空间时，补回原始用户消息索引。旧首轮、原交接轮、纯分页、原读写权限与原始历史不改。没有物体标签、动作建议、任务判定或禁止再抓。原姿态、接触、保护及历史成绩未改。

既有 benchmark 解释器及 PYTHONPATH，simulation 下执行 python3 rua_r05/results/D160/check.py，需本地 Basalt 模板和分词服务。前43轮绑定原 preflight SHA 并按每轮最后一次完整交换重建编号。第22、23轮无变化。第24、43轮各多18个输入 token，可用输出空间相应减少18，保留原投影兜底。原同版本测试前后结果见 before/after.json。当前185测179通过6原跳过。科学家执行，监工待复核。仅证信息可呈现，无模型生成或积分，不能解释再抓原因。
