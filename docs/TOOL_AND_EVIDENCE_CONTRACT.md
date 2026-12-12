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
