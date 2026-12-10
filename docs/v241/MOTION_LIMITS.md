# V2.4.1 生产运动限制与依据

本清单依据当前Python生产链路、冻结YAML及C++源码。数值未改变。模型速度、经验包络、运行保护和硬件能力分别解释。

| 参数 | 当前值 | 源码位置 | 阶段 | 依据 | 强制 | 配置入口 | 调整建议 |
|---|---|---|---|---|---|---|---|
| 七轴位置上下界 | J1[-1.396263,3.490659]，J2[-0.174533,3.316125]，J3[-1.570796,1.570796]，J4[0,2.443461]，J5[-1.570796,1.570796]，J6[-0.785398,0.785398]，J7[-1.570796,1.570796] rad | generated/v10_bimanual_stock_gravity.urdf；ros2/cartesian_outer_loop/core.hpp Model/Loop | IK、参考、指令 | 当前机器人模型与已验证控制保护 | 是 | URDF；本轮禁止改 | 保留 |
| URDF速度字段 | J1/2=16.754666，J3/4=5.445426，J5/6/7=20.943946 rad/s | 同URDF limit | MoveIt模型 | 模型声明，不证明当前机构可用速度 | 取决于规划器/覆盖配置 | URDF/MoveIt joint_limits.yaml | 不以该值作为提速授权 |
| MoveIt速度/加速度比例 | 0.15 / 0.10 | execution_worker/grasp_preparation.py settings；moveit_port.py _plan | 全局接近 | 历史实验规划参数 | 请求中生效 | 当前settings | 现场实测后单独决定 |
| MoveIt规划请求时间/次数 | 10s /10，响应等25s | 同上；moveit_port.py | 准备 | 原规划预算 | 是；取搜索剩余时间较小者 | settings | 不属于机械臂运动能力 |
| 候选搜索预算 | 默认90s，允许调用参数改变 | config/grasp_search.json；skill_preparation.py | 搜索 | 初次成功约15s，旧全搜索约334s的初始工程预算 | 求解/等待受deadline影响 | search_budget_seconds | 按实测调优，非硬件上限 |
| 预抓取起点偏差 | 每轴<0.01rad | execute_moveit_then_pose6d.py TRAJECTORY_START_TOLERANCE_RAD | JTC启动 | 已批准实验标准 | 是 | 常量 | 本轮保留 |
| 准备参考复用起点偏差 | 每轴<0.003rad，wire码完全一致 | HardwareHooks.reuse_prepared | 复用 | 工程适用性条件，失败转完整prepare | 是，影响复用 | 常量 | 不是额外停止速度门槛，后续按失效频率评估 |
| IK补偿后边界余量 | 2° | compensation_aware_reference.py bounded_reference | 准备 | 原求解器补偿headroom | 是 | reserve_rad参数 | 不在本轮改 |
| IK几何收敛 | 位置≤0.1mm，姿态≤0.1° | bounded_reference | 候选几何 | 原数值阈值 | 是 | 函数常量 | 保留 |
| 生产端点绑定 | 位置≤0.11mm，姿态≤0.0011rad | MoveItPlanningPort._validated_endpoint；HardwareHooks.validate | 准备/执行 | 匹配执行器端点 | 是 | 常量 | 保留 |
| 关节参考速度 | 0.12rad/s | config/pose6d_timing_envelope.json | Visual Align、Lift及自适应Approach纠正 | 历史参考/操作诊断经验，非独立硬件上限 | adaptive_timing=True时强制重定时 | JSON | 可作为下一轮参数试验对象，需负责人决定 |
| 关节参考加速度 | 0.0248326262rad/s² | 同上 | 同上 | 历史成功参考最大值，非硬件能力测量 | 同上 | JSON | 未证明是必要上限；先记录主导比例 |
| TCP参考线速度 | 0.0109076185m/s | 同上 | 同上 | 历史成功参考，非硬件极限 | 同上 | JSON | 同上 |
| TCP参考角速度 | 0.00556118785rad/s | 同上 | 同上 | 历史成功参考，非硬件极限 | 同上 | JSON | 可能主导慢姿态变化，需独立决策 |
| 重定时规则 | max(v比，sqrt(a比)，TCP线速比，角速比)，20ms取整，至多4次修正 | compensation_aware_reference.py retime_outbound | 参考生成 | 保留几何路径的时间缩放 | 是 | 同JSON；步长常量 | 可量化各比值，不能直接降低保护 |
| 原运动时间种子 | 局部8s，Lift24s；视原对准分支可覆盖 | continuation.py prepare_live/alignment_motion_seconds | 参考生成 | 历史实验种子，随后重定时 | 是，但最终可变 | spec/原override | 不是最终固定运动时间 |
| 起始保持 | adaptive 0s，legacy 2s | HardwareHooks.prepare | 六维参考 | V2.1已有时序 | 按分支 | adaptive_timing | 已没有生产无条件2秒保持 |
| 结束保持窗口 | 最大6s | retime_outbound；HardwareHooks.prepare | 六维结束 | 既有收敛预算 | 允许提前结束；超时未稳定则停止 | 当前常量 | 不是每次强制等待6秒 |
| 稳定条件 | 到位误差符合任务阈值；dq最大≤0.12rad/s；约0.5s内TCP变化≤0.5mm；有效span≥0.47s | node.cpp 310–328 | 终端完成 | 已实现经验稳定判据 | adaptive开启时是 | 位置/姿态由调用传入，其余常量 | 与0.12参考包络用途不同；本轮不更改 |
| 到位误差 | 默认3mm/1°；5mm仅显式批准当前试验 | HardwareHooks.assess；runner.arrival_position_tolerance_mm | 各运动技能 | 原任务验收 | 是 | launcher实验选项 | 本轮未获新5mm批准 |
| 外环纠正增量速率 | 0.01rad/s | config/moveit_pose6d_frozen.yaml | 六维闭环纠正 | 冻结成功控制配置 | 是 | YAML | 仅纠正积分速率，不是轨迹总速度 |
| 外环累计纠正与跟踪误差 | cap0.08rad；cmd−actual最大0.08rad | node.cpp Config/execute gate | 六维 | 既有控制保护 | 是 | cap可配置；跟踪阈值常量 | 保留 |
| 纠正死区与旋转权重 | 2mm；旋转死区2°；旋转长度0.08m | frozen YAML；node.cpp 94–102 | 闭环 | 原冻结控制参数 | 是 | YAML/C++参数 | 不是到位判据，不擅改 |
| 反馈过期 | 100ms | node.cpp 297；passive_guard.check_snapshot | 六维/CAN | 已验证通信保护 | 是 | 当前常量 | 保留 |
| guard心跳/父循环间隔 | 60ms | node.cpp；cartesian_outer_passive_guard.py | 六维 | 原通信/调度保护 | 是 | 当前常量 | 保留 |
| 瞬时报告速度停止 | 0.35rad/s | node.cpp 301；mit_reviewed_speed_policy.py | 六维/CAN | 原独立停止机制 | 是 | 原策略常量 | 两数据源重复监视，非乘法减速 |
| 持续报告速度停止 | >0.25rad/s持续30ms | mit_reviewed_speed_policy.py | CAN监视 | 原已批准策略 | 是 | 原常量 | 保留 |
| 位置窗口诊断/停止 | 诊断0.12，停止上界0.20rad/s；窗口0.10s | mit_operating_monitor.py OperatingPolicy | CAN监视 | 0.20于12月8日永久批准，量化区间解释 | 是 | 原策略 | 与参考包络职责不同 |
| 稳定锚点采集 | 30样本，50ms间隔，范围≤2编码步；最大7s | run_right_pose6d_steps.py capture | 六维修正prepare/reuse | 原保持参考绑定 | 是 | 常量 | 存在约1.5s采集成本，尚无证据支持本轮删除 |
| JTC→forward交接 | 交接前固定0.3s保持；切换完成后等待实际新反馈，最长2s | handoff_retained_jtc_to_forward.py | 控制权 | 原接管时序 | 是 | 脚本常量 | 没有旧固定3s退出等待；0.3s必要性仍待测 |
| 保护进程启动等待 | ready.json就绪；最长5s；10ms轮询 | HardwareHooks.correct | 六维启动 | 原guard实际就绪 | 是 | 当前常量 | 已替换旧固定2s sleep |
| 控制停止尾段 | J4 FF启用时最多0.2s撤销；该分支默认关闭 | node.cpp begin_stop/tick | 六维退出 | 原控制权处理 | 条件强制 | C++参数 | 不等于固定3s保持 |
| 开爪目标与时长 | 单滑块0.044m，3s/20步 | grasp_preparation settings | Approach张爪 | 原实际夹爪控制 | 是 | settings | 0.044m不是独立测量的总内侧开口 |

## 结论与建议边界

经验包络直接进入生产HardwareHooks.prepare的retime_outbound。它会把8秒种子重定时为更长参考，可能有工程保守性。历史数据不足以证明四个包络值是必要能力上限。实际运行停止阈值、外环纠正速率、参考速度包络和稳定判据作用不同，不能把所有0.12数值相加或混为同一速度上限。

本轮没有改变任何表中运动数值。建议下一阶段由研究负责人选择是否以独立的受监督实验调整经验包络，同时保留已有运行保护。尚无依据直接给出新的加速度或角速度数值。新实测应记录重定时主导比例、实际dq、误差、收敛窗口和静止间隙后再决策。

## 现有五个离线参考的主导缩放

以下直接分析已保存的V2.4数据，没有重做求解。四列分别为速度比、加速度比平方根、TCP线速比及角速比，最终时长还有20ms取整和离散加速度复核。

| E1候选 | 关节速度比 | 加速度缩放比 | TCP线速比 | 角速比 | 主导项 | 最终运动秒 |
|---|---:|---:|---:|---:|---|---:|
| 4 | 1.070 | 1.411 | 1.920 | 2.853 | 角速 | 22.90 |
| 41 | 0.931 | 1.316 | 1.927 | 0.559 | 线速 | 15.42 |
| 42 | 1.042 | 1.392 | 1.961 | 2.179 | 角速 | 17.48 |
| 43 | 0.970 | 1.343 | 1.930 | 0.345 | 线速 | 15.46 |
| 45 | 0.528 | 0.991 | 1.728 | 0.259 | 线速 | 13.84 |

这五例的主导项是TCP参考线速度或角速度，不能把全部延时归因于关节加速度。是否提高经验包络由负责人结合控制跟踪与现场证据决定。本轮不改变这些值。
