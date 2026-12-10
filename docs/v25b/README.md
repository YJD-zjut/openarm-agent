# RUA V2.5-B — Right-arm general actions

基线：V2.5-A `487a4f8`，之前局部修复基线 `3e17b3b53900a4d4b7dd768ebe202f2a2613d106` 保留。B单独提交，未合并其他抓取研究。

**本轮未启动机器人、未重启控制服务、未发机械臂/夹爪指令。新能力是生产入口已接线、离线验证，尚未通过首次真机验收。** 原MCP进程没有被重启，不能说当前运行进程已经加载新代码。

## 当前接口

新增一个 `execute_robot_action`，包含两个基础动作。复用 `get_grasp_attempt_status` 查询当前操作，避免再建重复状态工具（名称因兼容保留）。显式attempt_id历史接口仍可用；省略身份和after_operation的规则与A相同，跨抓取/基础动作共用原排他锁。

完整注册Schema见 [SCHEMAS.json](SCHEMAS.json)。工具启用沿用原armed会话机制，server新增 `--robot-actions` 是保持普通readonly入口不暴露新动作的显式注册选项，不是新的速度参数/审批层。实验launcher包含该选项；只在现场授权的范围使用。

### 相对末端动作

输入：`action=move_relative`、`arm=right`（唯一支持）、`frame=base|tcp`、`translation_m=[dx,dy,dz]`、`rotation_vector_rad=[rx,ry,rz]`，以及当前holding assessment/reason。两个向量都需明确提供；无旋转时给零向量。没有任意毫米级上限；原运动学、硬件、补偿、碰撞和动态约束仍可拒绝。

若当前TCP为 `[R,p]`、旋转向量的Rodrigues矩阵为 `D=Exp(w)`：

| frame | 目标平移 | 目标方向 |
|---|---|---|
| base（openarm_body_link0） | p+d | D R |
| tcp（动作前TCP轴） | p+R d | R D |

base旋转围绕当前TCP，不将TCP位置绕世界原点转动。向量不是Euler角；模长是旋转弧度，方向是旋转轴。平移与旋转使用同一动作前参考，不将平移再次乘以新旋转。

参考使用原 `MoveItPlanningPort._q` 选中的同一完整ROS关节样本，经同一URDF FK得到目标；不会拿另一接收时刻的CAN FK替换规划起点。CAN actual、wire、ROS原值及时间字段仍在实际反馈中分开保存。准备后起点不匹配时调用原 `refresh_motion_start`，更新同一目标，不简单改首点，也不把delta重复叠到新状态。

执行：当前feedback/scene → `_prepare_pose`（原补偿感知IK、MoveIt、稠密检查）→ 起点适用性核验/必要重规划 → 原路径复查 → `ExistingActuators.transport` → 原控制权交接 → `ExistingCommand.pose` → `execute_moveit_then_pose6d.py` → 原JTC/六维/保护/到位检查 → 实际TCP及新双相机观测。

这是通用相对目标的**规划执行动作**，不是高频视觉servo，也没有承诺低延迟。沿用已有8秒参考种子及原自适应重定时、规划缩放和到位标准；没有提高实际速度或放宽约束。

### 独立夹爪

输入 `action=gripper`、`gripper_command=open|close|release`，当前holding assessment/reason。close还显式提供 `ready_to_close` 和 `concrete_blockers`，映射到原闭爪程序的准入字段；不默认填true。这里不需要红块目标、preview或approached/aligned阶段。

- open/release沿用原slow gripper action：实测滑块目标0.044m、3秒/20步，其余原参数不变。
- close沿用原guarded closure：目标0.012m、6秒/32步、原CAN/反馈保护、stall/测量保持处理。原程序要求实测已张开，未放宽这个既有入口。请求effort仍是原3.0，不是独立验证的硬件力限。
- `check_gripper_sweep`是原opening sweep的参数化复用，使用同样完整关节消息、两个手指和原 `/check_state_validity`、当前ACM/附着模型。成熟Approach仍检查原0.044m opening sweep；没有增加允许碰撞对象。
- 若通用close与世界模型目标接触会被当前ACM判碰撞，返回具体contacts，不自动豁免。成熟抓取的原几何/接触语义仍保留。尚不能宣称此primitive已经支持任意新物体接触抓取。
- 回传真实ROS滑块及原action的finger_final/outcome（有记录时），并列目标值。滑块不是内侧开口、接触力或物体持有真值；缺失测量不拿目标值填补。
- contact_candidate、contact_or_empty_close_unconfirmed、action完成、物体成功分开。忽略原adapter便捷verdict作为物体真值，以原始outcome为准；不改成熟执行器算法。

## 携物、释放及绑定失效

基础动作不读红块Skill Graph作为准入。不新建通用任务状态机；一个 `general_operation.json` 保存原guarded动作回执/结果hash/driver/retained引用，供原StageEvidence识别“已发生通用动作”。

- 所有物理尝试在派发前消费独立bundle/写claim并使旧抓取绑定失效。成功则StageEvidence投影为general（不是伪造global/local/aligned），未知结果保持unknown。
- 同一MCP中的prepared bundles、previews、视觉task contexts被清除，原Snapshot仍可用于历史分析。跨MCP的旧抓取通过当前StageEvidence被拒绝。物理动作失败也不能重新使用旧bundle。
- **已有附着几何和touch links原样保留**，通用运动继续做携物碰撞检查，不删除物体或扩大ACM。
- 当前评估为candidate/holding但没有携物几何，不能声称已完成携物路径检查；返回carried_geometry_missing。新闭爪不会自动凭stall创建物体模型。Agent可继续使用成熟、已有证据支持的携物/Lift机制；通用动作不能替代原支撑离桌Lift。
- open与release都表达明确打开意图；不因二者命名不同再强求一次请求。可能有物体时保存release_pending，**不以开爪到位证明物体已落稳，不默默detach**。独立close不把contact变成确认持有。
- release_pending后的运动需要新的物体/场景证据与原SceneManager确认。当前尚无通用的Agent场景重建/释放核验工具；因此对任意新物体的“释放后继续搬运”仍有接口缺口，不能宣称完整通用Pick-and-Place已实现。物体世界位姿须由观测提供，不能由FK掉落假设填入。
- 仍可观察、使用明确历史观测、规划其他合法基础动作。重新进入成熟抓取需新的真实观察位/任务证据；现有操作者初始化脚本允许从已确认general状态重新规划观察位，**不会自动回位或放爪**。

未知执行返回同一身份和原回执，原active lock会保留，连显式旧式身份也不能绕过正在未知的操作新发运动。通用动作的中断/释放场景重建尚未提供新的自动恢复接口，不能声称已经支持所有异常下的自主继续；需利用实际证据与已有恢复/SceneManager能力核验，不能手工删锁冒充恢复。状态查询永不派发动作；没有引入第二个任务调度器。

## 实际修改及必要性

| 文件/函数 | 修改 |
|---|---|
| src/openarm_mcp/robot_actions.py | 真实Schema、armed校验、观测引用持久化、固定worker调用；不导入ROS/CAN |
| execution_worker/basic_actions.py | SE3相对目标、原ports/actuators组合、实际反馈与scene记录、结果摘要 |
| src/task_runtime/moveit_port.py | 原opening sweep复用为目标参数化gripper sweep，保留原Approach行为 |
| execution_worker/runner.py / contracts.py | 同一固定worker增加robot_action分支/允许精确argv，无任意命令执行 |
| server.py / launcher | 注册新tool，复用异步identity/current query，返回新双图；无新daemon |
| run_context.py / stage_evidence.py | 旧抓取绑定失效与真实通用回执投影，不给新动作强套红块阶段 |
| observation_pose.py | 显式操作者初始化可从已确认general状态重新规划，旧路径不重播 |
| attempt_jobs.py | 未知运动结果保留原lock；内部方法更名start_or_get以明确不是任意submit接口 |
| AGENTS.md | 删除过期Driver93011“当前”状态误导，允许注册relative意图，保留原始限制和首次现场授权 |

新增1个工具、1个注册flag、1个工具adapter类；没有新控制器、Supervisor、保护进程、审批流程、速度窗口、等待窗口或完整任务脚本。新增marker是原回执的绑定失效记录，不是独立恢复状态机。

## 离线验证与边界

- 真实SE3函数和当前URDF FK：base/TCP顺序、参考点、非交换旋转、finite值；没有真实控制运动。
- 真实生产MCP dispatcher/AttemptJobs：自动身份、跨类型当前查询、重复提交、finished ImageContent不转Base64文本、unknown保留lock。
- 固定runner main路由与RobotActions armed调用：worker/执行参数、完整观测引用；ROS和actuator被mock。
- 真实basic_actions.perform/run：规划→核验→派发顺序、变化起点刷新、碰撞拒绝不派发、独立开/闭/释放、附着保持、原始反馈/非成功真值、claim不可重放。MoveIt/反馈/scene/硬件为明确fixture。
- 原sweep循环用synthetic validity返回检查双指和collision contacts；未证明当前真实scene中的碰撞距离。
- 未验证：当前真机目标可达、实际相对运动误差、夹爪Action可用性、接触操作、释放落点、实时携物场景、动作速度、基线加速、自主任务成功率。

全适配器回归558项通过，见 [ADAPTER_REGRESSION.txt](ADAPTER_REGRESSION.txt)；定向基础测试21项通过，见 [TEST_RESULTS.txt](TEST_RESULTS.txt)。实际worker Python3.10的无运动导入/Schema/SE3检查见 [WORKER_IMPORT_CHECK.txt](WORKER_IMPORT_CHECK.txt)。测试环境先source ROS只为导入消息库，未启动ROS节点/驱动；外部服务均为fixture或临时mock服务。

全回归暴露并修正了：历史图像测试现在显式detail=full，default decision另有双图测试；静态import白名单精确登记jsonschema/uuid及新固定worker adapter（仍禁止任意ROS/网络/执行调用）；原preview空参数错误补充条件ROI说明；补齐ROS/external路径后运行全套，不跳过失败测试。没有放宽运行时安全检查来通过测试。

## 真机验收顺序（等待操作者）

1. 先固定3e17b3b进行要求的1—2轮原任务对照，分开启动排障与正常计时；再固定A比较接口错误/调用/干预，不边跑边改。
2. B新会话通过adapter loaded hashes确认实际版本；读取当前反馈、场景/附着和双图。
3. 操作者授权基础动作首次实验后，让Agent基于当前观测选择一个合理relative意图，程序新规划；不得直接执行本测试的数值/历史轨迹。随后独立验证空爪操作，再按真实场景验证携物/释放语义。
4. 保存真实成功与失败到RUA-experiments，并列Agent判断/操作者标注/独立视觉。当前没有新真机实验，数据仓库仍是634d0325b47e59baa2eddf6d5d763b9f75de8d60；未创建虚构实验Commit。

启动仍使用原 `integrations/codex_openarm_mcp/bin/openarm-experiment --confirmed`，但必须在相应固定版本、现场授权与实际准备就绪后；本轮未执行该命令。

## 低成本未来复用（本轮未实现）

绝对TCP目标可共用相对目标之后的_prepare_pose/guarded执行；通用坐标变换可复用当前FK和SE3数学；通用ROI三维定位需移除当前red_cube profile专用语义并保持真实相机标定来源；通用可行性查询可共用同一prepare路径但不执行。它们不是当前Agent已拥有的工具，也不以源码里有函数代替生产能力验收。
