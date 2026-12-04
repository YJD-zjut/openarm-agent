# OpenArm 持续任务闭环：实现、离线验收与真机接线状态

## 本轮范围

当前抓放实验按用户要求作废，保留原始记录，不继续它的动作或速度事件排查。
作废登记：results/experiment_dispositions/agent_pick_place_live_20261130_void.json。
封存成功基线20261130_agent_grasp_lift_v1没有覆盖。本轮开发没有发送机械臂、
夹爪、CAN查询/写入或在线Planning Scene修改，也没有调用GPT服务。

这是任务会话与真实接口的候选实现，不是“完整真机抓放已验证成功”。

## 已完成的闭环

Agent阶段决策 → 同一执行器完成整项技能 → 新RGB-D及执行反馈 → Agent下一阶段。

正常Mock通路：
OBSERVE → PREPARE_GRASP → GRASP → VERIFY_GRASP → TRANSPORT →
PREPARE_PLACE → PLACE → VERIFY_PLACE → COMPLETE。

一次grasp内部连续完成既有张爪、预抓取接近、最终接近、闭爪，不在每个小步骤
重复请求Agent。每一子操作仍通过现有控制器、检查和停止规则。

保留原有明确闭爪判据：若当前Agent请求没有提供grasp_ready=true且
concrete_blockers=[]，真实适配器不会伪造判据。它在最终接近后返回
AT_CLOSING_REGION，再由Agent看真实新证据决定闭爪。下一次只执行闭爪，
不会重做已经完成的张爪和接近。这个分支是异常/证据不足时的阶段边界，
不是为了减少调用而绕过既有判据。

## 文件与调用关系

| 文件 | 作用 |
|---|---|
| external/openarm_agent/openarm_agent/agent.py::run_manipulation | 接入原Agent包的统一入口；不自动替换为Mock |
| external/openarm_agent/openarm_agent/skill_graph.py::manipulation_choices | 新会话的技能选择入口；旧Mock/视觉演示不变 |
| src/task_runtime/session.py | SQLite持久任务状态、动作claim、结果、恢复、统一主循环 |
| src/task_runtime/executor.py | 一项技能内的确定性操作顺序与持久回执；未知结果不重发 |
| src/task_runtime/decider.py | 由当前状态生成提示，传入RGB/深度图；不硬编码旧PID或夹爪状态 |
| src/task_runtime/evidence.py | 复用ObservationClient，自动归档双相机RGB、原始深度和时间/内参/FK信息 |
| src/task_runtime/geometry.py | 复用GraspPreparer、PlacePreparer的目标与放置几何接口 |
| src/task_runtime/planning.py | 一次prepare完成候选生成、场景更新、IK与完整路径筛选 |
| src/task_runtime/moveit_port.py | ROS MoveIt只规划、开度采样与路径检查；没有执行/ACM豁免接口 |
| src/task_runtime/openarm_backend.py | 连接规划、既有动作、视觉验证与SceneManager生命周期 |
| src/task_runtime/subprocess_adapter.py | 现有JTC→6D、原慢速夹爪、原闭爪执行器的固定参数接口 |
| src/task_runtime/verification.py | 将Agent当前证据判定绑定到对应观测；不以夹爪命令宣告成功 |
| src/task_runtime/runtime_reader.py | 持续被动CAN+ROS反馈、当前驱动身份；零CAN发送 |
| src/task_runtime/camera_geometry.py | 复用原手眼/共同板变换链，明确未独立核验绝对精度 |
| src/task_runtime/wiring.py::assemble_openarm_session | 一次组装具体感知、规划、执行、场景、验证提供器；默认不使能动作 |
| scripts/run_manipulation_session.py | 单命令Mock/封存RGB-D回放验收，没有真机执行选项 |

不移植新的规划框架或控制器；所有电机控制仍委托原实现。

## 一致性与恢复

- 会话保存当前阶段、实际反馈、实发参考、几何来源、场景状态、准备产物、
  最近动作结果。RGB-D原始文件和SHA256与会话关联。
- 请求ID在任何动作回调之前持久claim。每个子操作也在调用之前记录STARTED。
- 超时或进程崩溃属于结果未知，不假定“没动”或“成功”。恢复只查询状态，
  不重新提交同一动作。
- 既有保护触发后标记INTERRUPTED，不自动尝试下一动作或提高门槛。
- 会话作废不会删除原始记录，也不会触发回退、松爪或断使能。
- 新帧ID不等于物体移动。遮挡不会清空历史几何，历史几何也不会冒充新测量。
- 当前反馈带来源标记，观测失败后不会把上一帧标成新鲜反馈。
- WORLD/GRASP_CANDIDATE/ATTACHED/RELEASE_CANDIDATE/WORLD使用同一物体ID。
  松爪完成只进入候选释放状态；视觉确认后才更新世界落点。
- 放置后的物体位姿由新RGB-D定位产生，不用目标位姿或松爪命令代替。

## 减少耗时的具体改动

1. Agent在逻辑技能边界决策，不对每个文件检查、控制器切换、保持采样再次询问。
2. prepare在程序内完成候选筛选。默认找到第一个完整可行候选即返回；只有
   明确请求候选比较时才继续规划其余候选，不重复规划全部36个候选。
3. MoveIt客户端持续复用，不为每个碰撞采样重新建立客户端。
4. 统一提示来自持久状态，去掉“夹爪仍接近闭合”等固定历史描述。
5. PID由新会话传入结果保存逻辑；旧入口保留兼容路径。JTC、六维控制算法、
   MIT参数、FF、原有数值门槛均未修改。

7次决策是正常脚本化Mock通路的测量结果，不是对实际GPT调用次数、真机速度
或成功率的承诺。证据不足、失败恢复及闭爪决策边界可能增加调用。

## 离线验收

测试：tests/test_manipulation_session.py及既有控制链/场景/抓取回归。
最终机器可读报告位于results/manipulation_closed_loop_acceptance_20261130_v1/。

验收覆盖：
- 完整抓取—附着—搬运—放置—视觉确认流程；一物体一身份，桌面/支架保留。
- 技能内部无多余Agent调用；动作完成与抓放成功分开。
- 抓取/放置不确定时不错误attach/detach或报告完成。
- 保护中止、丢失回复、调用后崩溃、请求去重、并发claim、读状态恢复。
- 作废中途不再派发后续子动作。
- 张爪和接近完成后若等待闭爪判据，恢复时不重放已完成动作。
- 旧PID、缺少当前观测、几何来源和提示状态一致性。
- 原始RGB-D sidecar解码，物体到TCP换算、既有控制链回归。
- 只规划提供器生成未授权执行的bundle，真实执行入口默认disarmed。

回放严格标记为Mock或archived_RGBD_plus_Mock；没有实际调用GPT、没有真机
成功声明。RGB-D回放实际解码16帧深度，动作/验证判定仍是脚本化Mock。
第一次RGB-D回放的sidecar解码问题已标记VALIDATION_INVALID；以最新v4结果为准。

## 单命令复现

```bash
source /opt/ros/humble/setup.bash
PYTHONPATH=src:external/openarm_agent:$PYTHONPATH python3 scripts/run_manipulation_session.py \
  --output results/my_closed_loop_replay --rgbd-replay
```

若未source ROS，纯Mock不依赖ROS节点。回放不启动机器人节点、不发网络模型请求。
任务会话持久化为session.sqlite；显式--resume只恢复记录，不重新执行已完成请求。

## 真实接线与未验收项

assemble_openarm_session已明确连接：
ObservationClient → SessionGeometry → SessionPlanner/MoveItPlanningPort →
ExistingActuators/ExistingFrozenCorrection → SessionVisionVerifier → SceneManager。

调用方一次提供当前node/model、被动状态读取器、已有标定来源、规划设置、
放置几何选项、冻结控制配置与GPT后端。缺少提供器会明确失败，不替换成Mock。
它不负责电机上电/启动，不会自动重启驱动或加载另一套控制器。

尚未做：新会话在真实ROS服务下的集成验收、真实视觉验证质量和恢复成功率、
完整真机抓放与重复实验。这些不能用单元测试或脚本化回放宣称已经通过。

新协调器及宏技能仍是未投用候选流程。接真机前应先在新会话做只规划联调，
核对实际节点/控制器、当前参考、物体身份、放置策略和现有规则的对应关系。
新增或修改执行条件、数值阈值、接触条件、碰撞豁免仍须用户事先批准；
11月30日旧抬升的桌面接触豁免不继承。当前开发没有启用任何此类变更。
