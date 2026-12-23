# D149 [H]｜真实双动作图读取被批量规则误拒

科学家执行；独核待监工。0新增生成0积分；未热修改S028源码，衍生图未送在跑模型。

S028第42轮实际同时请求plan_image(p6,agentview)与plan_image(p6,robot0_eye_in_hand)，旧protocol以unsafe concurrent actions拒绝，原43.wire明确实收两次not_started，未执行绘图。这是两纯读取被并发动作规则误拒，不是模型从未请求或无法理解动作图。当前试次历史保留，不回填新图。

check.py复用原42.response、p6真实joints/record、原24.npz及snapshot实际像素SHA，原解析两拒绝，隔离候选解析两接受。实际同一已编译手几何和原图投影函数成功产出两衍生PNG，原图/候选身份、执行授权为空/非新采集均在audit。临时身体仅数据和路径，无worker派发。混入gripper和缺快照负控仍拒绝。

candidate.patch为最小候选：只补两个以上plan_image纯读取批量，逐个仍做实际源/状态/参数验证，原消息循环每个extra单独保存，不增加动作权限，不自动看图、不改目标/控制/保护。待当前S028终态后再定向集成回归，不重启旧ID。新图只代表采样IK手几何，不证明真实接触或路径净空。

补充实际同类限制：第67轮同时last_receipt与sensor_history目录读取也被同样拒绝。sensor_batch.py在无当前快照条件下重放真实选择，纯档案候选接受两读、混gripper仍拒绝。仅解析未执行工具、未送原模型；候选不建立快照或解隔离。此项与双动作图属于同一纯读取批量契约缺口，终态后一并定向修复，不另建通用调度框架。
