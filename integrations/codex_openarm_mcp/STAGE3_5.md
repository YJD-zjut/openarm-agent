本轮后续修复以 [问题修复报告](acceptance/stage3_5_fixes/REPORT.md) 为准：独立宿主、三段检查、明确历史开爪场景及不可变回放工件已更新；以下为初次验收时的接口说明。

# Stage 3.5：几何预览与隔离 MoveIt 检查

本阶段无真机运动、无夹爪命令、无生产 PlanningScene 写入。全部结果仍
`ready_for_execution=false`。完整验收及未通过项见 acceptance/stage3_5/REPORT.md。

## 新工具与调用关系

`--bridge --skills --replay --grasp-preview` 启用共12工具；原默认2工具、
原 `--bridge` 七工具及 Stage3.4 十工具模式保留。之前并不存在 preview_grasp。

| 工具 | 必填输入 | 输出 |
|---|---|---|
| prepare_grasp_preview | snapshot_id、camera_name=d415/d435、object_id=red_cube、strategy=top_down/side/oblique/auto、bbox_1000=[xmin,ymin,xmax,ymax] | preview_id、原算法候选、目标/深度证据、FK/外参/接触偏移来源、验证层级和拒绝原因 |
| check_grasp_plan | preview_id、candidate_id | IK错误码、关节限位、各目标状态碰撞、预抓取路径结果、未检查段、失败类型及历史场景假设 |

bbox 坐标是相对图像宽高归一化到0–1000的完整目标范围，严格保持原算法顺序，
不能采用 [xmin,xmax,ymin,ymax]。缺参错误会列出缺失的规范字段名，不回显未知输入值。
模型不能提供 TCP XYZ、关节目标、外参矩阵、任意 URL/文件或 geometry_verified 标志。

```text
Codex：看图、选ROI/相机/策略、选候选、解释拒绝与下一步
  ↓ stdio
GraspPreview → SnapshotStore同帧证据
  ├─ preview_object_grasp → 原 recover_top / mask_surface / contour_surface
  │                         → 原 grasp_candidates → TCP预抓取/夹持/抬升矩阵
  ├─ 原 SerialChainKinematics：封存URDF + 该帧实测右臂7轴 → 编码器FK
  └─ 固定 POST 127.0.0.1:18766/check（受限内部协议）
       → 独立domain73 /openarm_mcp_planning
       → 原MoveIt /compute_ik、/check_state_validity、/plan_kinematic_path
```

没有调用旧 GPTBackend、SessionPlanner、SkillExecutor、执行器或 JTC/六维控制入口。
审查过 prepare_grasp.preview_from_rgbd / prepare_grasp，它们要求已验证几何/夹爪条件；
没有把这些条件改成true绕过。cube50_pose / block_pose6d_estimator 仍保留原实现。
本轮入口选择原 object_grasp 的显式未验证候选路径，不复制一套感知/抓取算法。
当前三份纯核心源文件须与封存版本逐字相同，否则初始化拒绝。

## 几何来源与验证分层

候选只对绑定同帧 RGB-D、关节及 revision 的历史回放启用。当前没有独立核验的
实时外参注册接口，故实时缺状态/深度/外参时返回明确 blocker，不能静默套用旧标定。

历史链沿用封存 preview_session_board_grasp 脚本：20261127手眼 + TCP定义差异变换
+ 共同标定板第0行生成固定D415外参；D435为该帧FK乘历史手眼。均标记独立核验不足。
接触偏移13.4202646484mm是URDF理论值；不是实测TCP或经过核验的物理夹爪接触中心。

config 的50mm目标尺寸、55mm预抓取净空和105mm抬升候选距离来自原封存预览配置。
105mm是假想候选，不是成功样本实际执行的30mm抬升，也不构成新的运动授权。
候选含进入方向、物体宽度、opening_check等原有证据；实际开度/净空未知就保持unknown。

- candidate_generated：是否实际生成六维候选。
- geometry_validated：本轮保持false，外参、接触中心及物理夹爪验证不足。
- motion_plan_validated：完整路径未覆盖，保持false；端点IK不能冒充整段规划。
- ready_for_execution / execution_authorized：始终false。
- planning.goals.pregrasp.path_validated：单独报告实际预抓取规划与返回路点碰撞检查。
- planning.unchecked_segments：pregrasp_to_grasp、grasp_to_lift。

抬升目标IK/静态碰撞通过不代表抬升路径通过；路径检查也不是连续物理扫掠或真实碰撞证明。
没有恢复基线的补偿感知wire-reference/JTC执行起点连续性，本轮只检查观测关节起点的规划假设。

## 隔离场景与权限

生产域为0。本轮独立规划域73、ROS_LOCALHOST_ONLY=1、namespace固定。
launch只启动一个MoveIt节点，allow_trajectory_execution=false、
moveit_manage_controllers=false，并禁用MoveGroupMoveAction/ExecuteTrajectoryAction。
不启动任何驱动、控制器、轨迹动作客户端或电机接口。

隔离worker仅有固定GET /health、POST /check，输入大小受限、无动态路由或文件路径。
MCP只提交缓存候选，不能把它当成任意ROS/HTTP代理。SDK进程仍禁止ROS、CAN、子进程；
只新增固定18766 TCP能力作用域，原网络限制测试仍保留。MCP响应有类型、大小及读取期限限制。
worker不能通过环境参数选择生产domain；启动断言domain73和localhost-only。

每次检查从封存 scene_before.txt 安全解析ROS构造字面量；使用AST白名单，不使用eval。
保留 front_table 原实测尺寸[0.4,0.6,0.329665]、位姿和right_d435_bracket_envelope。
只在隔离副本更新红块位姿；规范目标映射 red_cube→current_target_red_cube。
封存该组件快照的ACM为空，采用原SRDF禁碰默认，不添加目标/手指或目标/桌面豁免。
因此这不是生产场景的完整实时镜像，也不声称完全恢复当时所有未保存场景配置。

历史Scene中的左臂及夹爪值是明确的规划假设，不是当前测量。尤其初始手指位置
约0.00214m，成功基线预抓取计划另注明planning_open_gripper_m=0.044。
本轮没有暗中改成张开或新增开爪动作，所以夹持终点手指/方块碰撞拒绝是合理结果。

## 安装、启动与停点

独立SDK .venv增加可选geometry依赖组，未升级系统/ROS Python：

```bash
.venv/bin/python -I -m pip install -e '.[geometry,replay]'
```

ROS侧仅使用已有系统Python3.10环境及原MoveIt安装，不安装或升级ROS依赖。
需要只规划诊断时，单独启动以下两个已核查的隔离进程；不得替换为执行版旧launch：

```bash
source /home/yjd/openarm_ws/install/setup.bash
ROS_DOMAIN_ID=73 ROS_LOCALHOST_ONLY=1 ros2 launch /home/yjd/openarm_skill_graph_demo/integrations/codex_openarm_mcp/planning_worker/isolated_moveit.launch.py
# 另一终端，同样source工作区
ROS_DOMAIN_ID=73 ROS_LOCALHOST_ONLY=1 /usr/bin/python3 /home/yjd/openarm_skill_graph_demo/integrations/codex_openarm_mcp/planning_worker/server.py
```

本轮验收完成后关闭隔离进程。Profile保留12工具，副本未运行时check工具如实返回
isolated_moveit_unavailable，不自动启动后端或驱动。只读Bridge继续保留。

测试：`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -I -m pytest -q`。
experiments/stage35_offline.py是明确的程序化策略矩阵，不是GPT决策；
experiments/stage35_acceptance.py复用原CLI传输记录器，由真实Codex自主决策。
不要把离线枚举策略、Mock故障或历史回放当作真实自主抓取成功率。
