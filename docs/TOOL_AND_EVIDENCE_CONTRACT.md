# MCP 工具、坐标与反馈证据速查
2026-12-12｜V3.1。以实际注册 schema、源码及 AGENTS.md 为准；不新增接口，不是运行任务模板。详细见 [V3](RUA_V3.md) 和 [V3.1](RUA_V31.md)。

## 1. 接口选择
| 工具 | 功能 | 边界 |
|---|---|---|
| get_adapter_status / get_adapter_capabilities | 适配器状态、机器人能力与注册工具 | ready 不等于现场可执行 |
| get_robot_snapshot / get_robot_state / get_camera_image / get_camera_depth / get_camera_intrinsics | 真实观测与本体状态 | 区分同快照复读、新鲜数据、部分缺失及历史回放 |
| inspect_scene | view/pixel/segment/segment_many/object/scene/relation/surface/grasp_geometry/collision | 只读，几何候选及影子占据无执行权限 |
| execute_robot_action | 受保护右臂相对运动、独立夹爪 | 当前状态、载荷、参数、授权及操作身份必须满足 |
| prepare_grasp_preview / check_grasp_plan | 已有兼容抓取候选与隔离诊断 | 候选不等于可执行或已夹持 |
| prepare_skill_execution / execute_skill | 当前绑定的技能准备、执行 | 使用新鲜、有效且未消费的包 |
| execute_grasp_attempt | 可选复合抓取 | 不是必须流程，不代表通用物体已支持 |
| get_operation_status | 查询操作身份及结果 | pending/unknown 不得重发或并行运动 |

## 2. 坐标与观测
平移单位 m，旋转向量单位 rad；Base 与 TCP 轴不同，基座相对旋转绕当前 TCP。TCP 位移方向在 Base 中为当前旋转矩阵乘局部位移。不要根据相机画面左右猜测机器人轴；读取实际姿态和坐标约定。光学像素、相机坐标、Base、TCP 不能混用。D435 转 Base 依赖配对关节及手眼关系；无可信外参不伪造 Base 点。D415/D435 不保证硬同步。支撑面、遮挡后的外形、隐藏夹指和推测接触中心必须区分测量与假设。

## 3. 证据层次
请求接收 ≠ 规划成功 ≠ 执行尝试 ≠ 运动完成 ≠ 物体达到目标。闭爪完成、接触候选、夹持证据和任务成功独立记录。缺失深度不证明空闲；FK 到位不证明外部绝对精度或物体随动。执行超时/进程异常可能已有部分运动，unknown 不能当无运动。
V3.1 action_effect 仅独立分析，不修正命令、不替代成功评分。记录独立意图、名义动作、规划参考、实际前后 FK、外部效果及证据来源；没有独立标签就保留 unknown/null。回执 bundle/operation 与动作身份不匹配时拒绝新执行，先协调真实状态。

## 4. 操作会话与开发会话
现场 Agent 通过已批准的 guarded MCP 使用机器人，不能读取盲测预期、历史答案、源码或绕过工具发裸命令。开发 Codex 在离线模式查源代码和实验材料，不能因拥有 shell 就擅自执行硬件。默认 profile 不武装；启用实验 launcher 的前置条件见运行手册。任何通用抓取预览、推测箱体、动态碰撞影子不改变旧生产执行许可。

## 5. 现场工具可见性与身份核对

以 2026-12-12 本机 profile 和 [launcher](../integrations/codex_openarm_mcp/bin/openarm-experiment) 静态内容为依据，实际会话仍需列出工具。

- 默认 profile 含 --replay 和 --skill-execution，无 --arm-skill-execution、--robot-actions。工具列表中有 execute_skill 不表示已获执行许可。正式 launcher 覆盖参数和白名单，含基础动作及状态查询，不提供回放。--bridge --scene 是独立只读子集。
- snapshot_id 定位采集，revision 绑定相机帧。measurement_id 指向一次分割测量，object_id 可由未经证实的跨视角联系延续。segment_many 各组可重叠。grasp_geometry 的 geometry_only 和 preview 都不能提交执行。collision 的 extend_to_support 是影子假设。
- [attempt_jobs.py](../integrations/codex_openarm_mcp/src/openarm_mcp/attempt_jobs.py) 用 attempt_id 查既有操作，用当前完成的 operation_number 作为下一操作的 after_operation。二者互斥。重复 after_operation 可返回同一后继，operation_changed 须查当前状态，不能递增猜号。实验 ID、操作编号、动作 bundle_id 与观测 ID 不可互换。
- [task_preparation.py](../integrations/codex_openarm_mcp/execution_worker/task_preparation.py) 的观察位准备可能写 MoveIt。prepared 或 hardware_commands=0 均不保证完全只读。[basic_actions.py](../integrations/codex_openarm_mcp/execution_worker/basic_actions.py) 另查保护场景和操作后观测。不得为绕过缺失证据伪造新任务 ID。
- [执行结果适配器](../src/task_runtime/subprocess_adapter.py) 拒绝已有结果文件。非零退出、损坏结果和保护停止要保留原始证据。contact_or_empty_close_unconfirmed 表示空闭合或接触未区分，contact_candidate 仍需物体随动证据。release_pending 未协调不能清除附着物或假设已放置。

保护场景恢复为现场维护 CLI，不注册为 MCP 工具。新版 MCP 在准备和执行入口使用共享锁，异步派发后继续由 active.json 标识在途工作。维护写入要求独占锁且无在途操作。遇到 scene_maintenance_pending 时仍可查询操作状态，不得换任务身份重试。维护回执的 execution_authorized 恒为 false。

E1 001 后，武装 basic actions 会话的 get_adapter_status / get_adapter_capabilities 增加 station_history。仅比对本地启动与当前参考文件、最近生产场景记录及配置摘要，报告记录 PID 和回读年龄。不查询实时驱动、控制器或净空，不用于放行。缺失、冲突、陈旧证据不得解释为当前安全。已启动的 MCP 进程不会热加载。

### 六维补偿和到位证据
常规右臂 move_relative 经 basic_actions.py → ExistingActuators.transport → ExistingCommand.pose → scripts/execute_moveit_then_pose6d.py。构造参数 correction=None 不代表跳过 pose 内部补偿。观察位同样使用受保护位姿执行链。核对 src/execution/moveit_pose6d.py 的 prepare_pose6d、pose6d、new_observation 和 arrival_check。仅 MoveIt 成功不可标记到位。补偿前的方向、峰值偏差和部分运动仍须记录。若修正路径未通过碰撞检查，停止并核实实际状态，不允许跳过检查或改发补偿动作。该默认约定不改变夹爪、接触操作或持物授权。

2026-12-12 现场人员补充，当前 D435 安装位置下夹爪全开时右指在视野外。E2 的开爪样本与此一致。右指不可见时记录不可见，另列滑块实测、指爪几何预测及图像证据。不能因缺失右指画面判定打开失败，也不能据此认定指间无接触。

规划端 endpoint_*.json 的 accepted 仅指名义 FK 终点一致。attempts 中的 refinement 记录精修前后残差及是否采用。此证据不代表路径有效、动作执行或物理到位。MCP 参数和拒绝码保持不变。

### 支撑面候选对比
prepare_grasp_preview 的 support_summary 说明是否请求支撑、拒绝原因或几何差异。仅在有平放证据时成对提供 support_region_1000 与 support_reason。auto 模式在各自 camera_regions 内独立提供。hypothesis 仅代表几何假设，不能证明路径可行或授权执行。

### 指尖与桌面模型间隙
当前相机预览的 nominal_grasp_table_mm 为名义全开时抓取终点左右指碰撞网格到配置桌面上平面的有符号毫米距离。finger_table_model 记录来源。准备 approach 成功后 nominal_finger_table 区分 MoveIt 离散路点和末段参考采样，各自报告两指最小值。负值表示越过无限延展平面。缺失或 unavailable 为未知。未覆盖连续轨迹、真实跟踪、其他障碍物及全臂，不能授权执行。明确的有序 candidate_ids 优先于代表性分组轮询；仍在首个通过准备的候选停止。未通过完整规划的候选不能视为可执行。

prepare_skill_execution 的 approach 可选 compare_only=true，限 selected 范围与同一预览的多个 candidate_ids。沿用原有规划场景事务，可能更新目标，不生成执行包。compared 不保证有成功路径，检查 comparisons、checked 和预算。必须另行按当前证据重新准备。跟踪对照仅指末段三条历史编码器 FK 的同采样指尖下偏，固定全开模型。hypothetical_remaining_mm 是名义最小间隙减最大历史下偏，不是安全下界或准入阈值。

### 候选切换
approach 的 prepared 和 compared 回执含 alternative_review。统计同一会话的快照与预览，按任务约束过滤。代表项仅作终点几何对比。已比较成功的候选仍可按 selected 单独准备，比较本身无执行权。search_scope=remaining 仅适用于 prepare_skill_execution 的 approach，继承上次约束，可缩小但不能扩大候选范围。预算超时不算已评估。缺少历史覆盖或已无备选时不调用执行器。更换快照或预览后不可套用旧计数。

在同一个 MCP 服务会话中，新的 approach 准备请求进入处理时即撤销旧 approach 引用，包括比较和后续失败。不得从其他会话重用旧包。发生未知执行状态、保护中断或部分运动时先核实回执，不通过换候选绕过恢复要求。
