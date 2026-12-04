# Stage4 最小执行接入（首个技能）

目标是复用原真机链路，不替换控制器、Skill Graph或Harness。

## 已实现

新增一个MCP工具 `execute_skill(skill="approach", bundle_id="...")`。
`approach` 为原 Skill enum/`grasp_cycle_choices` 名称，当前仅连接此技能。
不宣称go_to_ready/move_to_object/grasp_object等名称存在；闭爪/抬升/放置尚未注册。

- 默认服务不暴露执行工具；`--skill-execution`暴露工具但**只验证文件**。
- 现场首次手臂运动确认后，单次实验启动加 `--arm-skill-execution` 才调用原执行器。
  这只是现有启动参数，不是新授权服务器/令牌系统。
- 默认Plus/OAuth/APIKey不修改。OpenArm Profile已备份，仅给现有MCP args加
  `--skill-execution`，enabled_tools加`execute_skill`；当前未armed。
- 模型只选技能和程序准备的bundle_id，不接收路径、坐标数组、shell、任意ROS/CAN请求。
- 固定系统Python子进程调用独立runner，stdout仅结构化结果；原执行器输出写日志。
  审计保护仅对精确runner argv临时允许Popen，任意shell/网络/其他进程仍拒绝。
  子进程是有物理权限的受信任适配器，不宣称继承只读进程审计沙盒。

## 原有执行链

runner先读固定 `runtime/skills/<bundle_id>/bundle.json`，复用原
`openarm_agent.skill_graph.grasp_cycle_choices(phase,evidence)`，再复用原
`scripts/execute_moveit_then_pose6d.py:validate_files()`。
通过时调用**原脚本**，不更改duration、容差、控制器或安全阈值；原run_chain检查
新鲜反馈、起点、连续参考、JTC/6D目标一致性、实际绑定修正走廊、异常停止和到位。

现有JTC/forward交接仍需在具体执行准备时使用原交接脚本；不能从不满足控制器
条件的状态盲目调用。当前MCP不启动驱动、不自动配置硬件/MoveIt。

技能包包含同目录plan.json、goal.json、review.json及其SHA256，manifest至少为：

```json
{
  "skill": "approach",
  "source": "current_robot_planning",
  "replay": false,
  "phase": "prepared",
  "evidence": {"current_geometry_ready": true, "path_reviewed": true},
  "driver_pid": 123,
  "revision": "actual planning observation revision",
  "task": "user natural language task",
  "sha256": {"plan": "...", "goal": "...", "review": "..."}
}
```

manifest由程序准备，不由模型工具参数构造。历史baseline/isolated诊断轨迹不可直接
封装成current_robot_planning；必须通过当前实际状态、保留wire参考、修改后路径碰撞/
动力学检查及原review要求。review不能由模型口头“通过”替代。
不引入另一个任务管理数据库；原执行器已有request_id一次性记录，此处仅保留一次
MCP分发记录，防止重复调用。同步返回原result.json与日志目录、耗时、failure_reason；
失败/未知不自动重试。运动完成不等于物体抓取成功或任务成功。

## 验收与实际缺口

- 原183回归+新增11项（Mock分发/图谱拒绝/禁止路径命令/真实stdio拒绝）通过。
- 真实Codex默认disarmed调用已测试，结果见acceptance/stage4/。
- 最初将disarmed工具也标成destructive，CLI never审批模式拦截；改为按实际armed状态
  标注：disarmed验证read_only，armed执行destructive。不是将物理动作伪装成只读。
  真正armed工具仍需Codex正常审批渠道/已确认实验会话；已完成单次用户确认的真机approach，见acceptance/stage4/REPORT.md。
- 当前没有current-state执行技能包；之前通过的是诊断规划，不能视为可直接执行。
  硬件恢复后需把新鲜候选连接原MoveItPlanningPort/连续参考review产物，再登记bundle。
- 已完成一次Codex MCP真机预抓取动作；抓取/抬升尚未完成。首次手臂动作需用户现场确认；确认后在本轮限定任务内
  不重复询问同一授权。闭爪/抬升连接待首段成功后按原有链路最小补齐。

现场只读CAN检查发现右8仍state1、左8state0，驱动进程不存在；没有自动disable或
覆盖参考。需要现场重新上电并确认state0后恢复原启动，不从“进程退出”推断电机禁用。
