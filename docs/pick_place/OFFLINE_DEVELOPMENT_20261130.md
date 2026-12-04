# OpenArm Agent 抓放最小开发与离线调试记录

日期：2026-11-30。所有结果均未授权硬件执行。

## 当前事实与范围

用户明确说明：当前未在实验，双臂下垂。封存基线的 raised 状态是历史状态。
ROS JointState 或模型场景不构成对当前物理姿态的独立验证。
本轮未发送机械臂/夹爪动作，未调用 ApplyPlanningScene 修改在线场景。
调用了观测只读接口、GetPlanningScene、GetStateValidity 和 MoveGroup(plan_only=True)。
未修改封存基线、MIT、重力前馈、JTC 或六维闭环控制参数。

## 1. 复用清单

| 组件 | 复用方式/状态 |
|---|---|
| RGB-D采集与传输 | scripts/run_readonly_robot_bridge.py；现有快照时间、内参、深度与关节信息 |
| 修正深度反投影 | src/planning/prepare_grasp.py::backproject_target |
| 抓取候选与几何 | object_grasp.py、grasp_frames.py、cube50_pose.py；未重写 |
| 机器人FK与限位 | SerialChainKinematics；用于离线IK和端点复核 |
| 桌面和支架 | 保存原场景完整几何，不使用历史默认桌面尺寸 |
| 执行链 | execution.moveit_pose6d.run_chain；通过显式注入HardwareHooks复用，未执行 |
| Skill Graph | 老入口不变；新增技能名称及独立任务候选分支，尚未替换线上Agent循环 |
| 视觉验证 | 复用既有多模态证据思路；新放置判定接口仍依赖外部证据评估器，尚无实机放置数据 |

## 2. Google 对应关系

参考仓库：https://github.com/google-deepmind/robotics-antigravity-plugin

- motion-planning/scripts/motion_planner.py：借鉴 Scene3D 的命名/分组几何管理思想。
- RobotArmPlanner.attach_object_at_world_pose：记录 inv(T_base_TCP) @ T_base_object。
- attached_object_pose：T_base_TCP @ T_TCP_object。
- ee_pose_for_object_pose：T_base_object_target @ inv(T_TCP_object)。
- detach_object：对应MoveIt中同ID的attached移除和world重建，而非复制其MuJoCo实现。
- fr3_session.py：借鉴分阶段结果与历史保存；不复制其控制器、自动重试或停止策略。
- pick-and-place/SKILL.md：参考阶段观察与反馈组织，不采用其中的接触、重试、姿态或阈值建议。

本地代码为独立适配；没有安装或运行Google插件，没有移植MuJoCo/FR3控制器。

## 3. 文件和调用关系

- src/scene/manager.py：SceneManager；WORLD→GRASP_CANDIDATE→ATTACHED→RELEASE_CANDIDATE→WORLD。
  - update_world、grasp_candidate、attach、release_candidate、confirm_release、remove_world。
  - WORLD/ATTACHED转换通过同一次场景diff提交；确认读回后才提交本地成功状态。
  - 服务结果不明或读回不一致时保留RECONCILE_REQUIRED，不自动重试。
  - 静态保护、相同ID去重以及可选legacy alias冲突检测。
  - 本地状态保存用于单进程恢复；尚未实现多进程写锁和自动故障恢复。
- src/scene/ros_backend.py：MoveItSceneBackend，Apply/Get服务适配；处理CollisionObject.operation的ROS octet类型。
- config/scene/measured_20261130.json：原桌面/支架完整几何及来源哈希、机器人URDF路径/哈希。
  - 当前为保护与核对清单；缺失静态物体的恢复仍需显式接线，不能声称已有自动启动恢复。
- src/planning/prepare_place.py：支撑面拟合、区域凸包与物体足迹检查、物体→TCP转换。
  - clearance和preplace offset必须由调用方提供，没有新增硬件默认值。
  - center_uv_m用于区域内候选位置；整个足迹必须留在观测区域凸包内。
  - 凸包不表示遮挡孔洞或未建模障碍物自由；仍需完整场景碰撞检查。
- external/openarm_agent/openarm_agent/place_preparation.py：PlacePreparer，把Agent多边形选择与同快照RGB-D连接。
- src/execution/pick_place_session.py：记录历史，TRANSPORT/PLACE复用run_chain；松爪为注入的已审查操作。
  - 默认不执行，未启用线上硬件入口。
  - verify_place消费外部多模态证据，不能把gripper_open当成功。
  - 松爪不确定时保持RELEASE_CANDIDATE；不能把该碰撞模型当真实仍夹持的证明。

调用链：Agent选择区域→PlacePreparer→prepare_place→离线IK筛选→MoveIt只规划→
待审查的原执行链→松爪→新RGB-D评估→SceneManager确认释放。

## 4. 离线验收与规划调试

结果根目录：results/pick_place_development_20261130/。

### 自动化检查

在source /opt/ros/humble/setup.bash环境下：

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:external/openarm_agent:$PYTHONPATH \
python3 -m pytest -q tests/test_scene_place_lifecycle.py \
 tests/test_moveit_pose6d_chain.py tests/test_object_grasp_pipeline.py
```

结果82 passed。包括：
- 原场景WORLD/ATTACHED/释放回WORLD、状态重新加载。
- 同ID及legacy alias重复检测、静态物体保护。
- 服务成功但读回不符时不报告成功。
- 不确定放置不detach、默认执行入口零动作。
- ROS消息序列化，无服务/硬件调用。
- 100组随机旋转和平移下物体→TCP→物体闭合一致。
- 倾斜支撑面、区域内候选和足迹越界拒绝。
- 既有抓取/控制链回归。

### 原始失败原因

原历史ROI候选预放置/放置均返回GOAL_STATE_INVALID(-27)。
MoveIt日志显示无法采样合法目标状态。
对每个目标16个离线IK初值，未找到满足原模型关节限位的精确解；
最佳位置残差分别25.83mm/46.86mm，姿态残差0.371/0.434rad。
这不是数学上的全局不可达证明，但足以否决这组候选；没有放宽限位或容差。
原区域进一步进行位置/朝向有限搜索，24个足迹合规候选，未找到同时满足两端IK者。

### 更大历史区域测试夹具

使用同一保存RGB-D帧中更大桌面ROI，属于另一个离线测试夹具，
不是当前Agent已批准的放置目标。保留原失败数据，不覆盖。
24,048个原桌面平面带内点，拟合残差1.080mm；这不是基座绝对精度。
有限搜索28个足迹合规候选，2个同时有预放置/放置IK解。
按相对历史抓取关节变化较小选择一个；不要求用户指定移动方向或毫米数。

结果：wide_region_fixture/。
- reachable_selection_audit.json：完整候选搜索及原限位IK残差。
- preplace_moveit_plan.json：MoveIt SUCCESS(1)。
- place_moveit_plan.json：从上一段规划终点开始，MoveIt SUCCESS(1)。
- endpoint_collisions.json：精确IK两端均valid，无碰撞。
- plan_verification.json：141+131=272个规划及区间插值采样状态均valid。
- 规划端点FK误差约0.817/0.946mm，姿态约0.00616/0.00523rad；是模型规划误差。
- 碰撞检查前后world及attached几何一致；没有全局场景更新。
- 没有桌面接触豁免或ACM修改。

所有起点为明确记录的历史状态测试夹具。
这些计划没有当前真机起点绑定、命令连续性接续和六维修正走廊验收，不能直接执行。
零间隙放置几何也不等于物理接触策略已批准。

## 5. 下一次真机实验方案（未授权）

1. 当前双臂下垂，从新鲜双相机观察、可核实的关节/夹爪反馈重新建立任务状态。
   不沿用历史抬升、持物、抓取坐标或旧执行起点。
2. Agent定位红块及选择宽敞放置区域；同时给它完整RGB-D、变换来源/误差限制、场景与执行历史。
3. SceneManager以一个规范物体ID管理世界目标。现有桌面/支架先读回核对，不用默认模型覆盖。
4. 程序产生抓取与放置候选，进行限位IK筛选、携物MoveIt规划与原六维修正走廊检查。
   未找到解则返回具体失败原因，交Agent重新观察或选择目标；不放宽阈值。
5. 抓取后记录实测TCP和物体相对变换；完整证据确认后持久attach。
   抓取验证所需有限抬升仍需单独生成规划，历史30mm接触豁免不继承。
6. 给用户审查具体轨迹、接触/释放策略和已有执行规则，确认后再进行真机动作。
7. 松爪后获取新RGB-D和反馈，独立评价是否离爪、处于目标区域、落点误差、支撑状态及不确定性。
   无法确认则返回观察，不根据松爪动作成功自动判放置成功。
8. 保存阶段耗时、Agent输入输出、重观察次数、失败原因及原始RGB-D；后续才做重复实验/消融。

尚未完成：线上Agent真实技能调度联调、实时RGB-D到场景更新接线、静态恢复/歧义事务核对工具、
真实放置视觉评价实现与数据验证、接触策略审查、从当前真实姿态绑定的完整规划与真机验证。
因此结论是“历史数据下的放置候选选择与携物规划链路通过”，不是“完整实机系统调试完成”。
