# Simulation V0.2 tool contract

study.declarations(group) 是模型实际可见定义。原始声明随每次 request 保存。外层按白名单和 JSON Schema 验证，基础动作再按生产 schema 校验。operation_number 按会话从 1 递增，停止的已受理操作也占号。下一操作需 after_operation。未知工具和错误编号不下发。操作使预览及观测失效，观测或重搜也替换旧预览。支持 get_operation_status 复读。多调用按返回顺序执行，图像在该批工具反馈之后提供。首次观察前不推送场景。

- get_robot_snapshot、inspect_scene、get_robot_state、get_operation_status 全组可用。D/E 在快照附红色可见像素、有效深度数、表面估计与上次快照间表观位移。物体身份、遮挡、滑动或保持不能单凭颜色和滑块确认。
- check_motion、execute_robot_action 使用相对平移、旋转向量与夹爪语义，B 不提供。close 仍需 readiness 与空 blockers。带载运动需 candidate 或 holding，带载 release 需新观测、holding 与支撑保护。异常停机需重置。空闭合不能确认抓取。
- A 不提供下列复合工具。prepare_grasp_preview 从 D415 红色上表面生成 4×16 有界搜索，budget 控制本次上限，yaw_start 控制方向顺序。每个方向先当前关节再随机种子，重搜不保证未重复。D/F 附预算、已检查量、剩余量、原因和耗时。局部有界 IK 失败不能区分关节限位、局部极值和全局不可达。
- execute_grasp_attempt 消耗 preview_id，包含腕部复核。place_on_support 需要 snapshot_id、after_operation 及 x_m、y_m，适用桌面平行的兼容负载。仅实现局部搬放，不选目标和区域。执行前需当前快照和内部负载保护，未从图像验证支撑面。运动阶段可部分完成。
- 全组保留状态、错误、停止、部分执行、刷新标志。D/E 增加意图、操作前快照、阶段残差、首末 TCP、滑块及实际增量。stages.json 提供关节目标、名义 TCP、实际 TCP、运动中关节峰值跟踪误差。观察效应按相邻快照关联，跨多操作不能直接归因。

安全层使用私有状态限制接触和释放，不向模型返回物体真值。只有从观测关联的兼容目标可与右指接触。路径离散采样间隔至多 0.015 rad，在规划副本预测载荷刚性包络。执行使用自由体动力学，每步检查非许可接触、过度压入、滑移和连续丢失双指接触。起举、下放允许受限桌面接触。不是连续碰撞保证；夹指闭合主要依靠执行期保护。关联依赖最近可见估计，遮挡、同色多物、过期位置及支撑面倾斜可能导致拒绝或误差。执行停止不自动回滚。

## V0.3
P1 原始基础动作，K1 仅补身体先验，P2 增加绝对旋转向量，P3 增加自由姿态和单轴约束，P4 增加多候选，P5 同时允许组合。query_pose 使用 Base 系 TCP 位置米，旋转向量为绝对弧度，approach 和 closing 分别约束 TCP 的 +Z、+Y。最多 24 个起点、4 个候选。execute_pose 校验 plan_id 与操作身份、夹持判断、路径和执行残差。几何查询不读目标，不含夹爪操作。P 组中的组合工具只在 P5 提供。绝对带载运动有额外保持，历史相对运动保持原步数。

F1 返回每个方向的首个局部可行项，F2 接受可选 destination，并以估计负载和独立规划副本检查搬运、下降及松爪撤离路径。未模拟摩擦滑动。V1/V3 禁用自主基础动作，V3/V4 可用新鲜单视角或一致双视角。仅对单红块表面用 7 mm 中心和 0.14 rad 方位容差，尺寸偏差上限 9 mm。证据冲突不融合。E1 加身体响应，E2 加红色表面表观共同运动，E3 加最近四次证据。共同运动是几何比较，无法单独证明稳定持有。R 恢复任务不提供正确动作。

## V0.4 evidence
B0 retains ordinary V0.2 execution receipts, identity and safety, aligned observation, inspect_scene and state access. B1 adds detailed body/observation pairs. B2 keeps only measured action delta, slide, endpoint error if available and compact view comparisons. B3 has the same inline payload plus get_action_evidence(evidence_id) for actual returned snapshot_id or attempt_id. Strictly read-only; missing IDs give errors. Pulling history neither revalidates a preview nor obtains new observations. Full and compact are projections of the same public data. No truth-based routing. B2/B3 comparison includes cost of tool declaration.

Transform prior visible surface point using T_new inv(T_old); compare Euclidean residual to static displacement. At least 8 mm excitation, fit under 5 mm, advantage over 3 mm. Neither fit when both exceed 8 mm. Mark uncertain above 0.12 rad rotation, >9 mm span discrepancy or >7 mm inter-view center discrepancy. Otherwise retain ambiguity. Heuristic for visible red planes only, no persistent tracking, no held flag. All thresholds are simulation hypotheses.
