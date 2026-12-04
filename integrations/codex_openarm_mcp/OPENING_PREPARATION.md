# 原开爪准备接线

同一 execute_skill(skill="approach", bundle_id=...) 接口，无新增模型可调运动参数或独立开爪工具。

程序在原 MoveItPlanningPort.prepare_grasp_candidate 成功后，调用 execution_worker/opening_preparation.bind 登记可选 opening_preparation.json。绑定原计划/目标文件、原候选预抓取位姿、revision、driver_pid及原准备返回的开爪参数。SHA256写入原bundle manifest；已领取执行的包不得重写。没有此登记的旧approach包走原分支，不自动添加开爪。

armed分支调用关系：

1. 原 Skill Graph、文件校验与单次领取；原 HardwareHooks.preflight。
2. 原 PassiveRuntimeReader；原 prepare_grasp_candidate，包含原33状态开爪碰撞扫掠、按显式开爪假设的路径检查。
3. 原 validate_grasp，执行路径仍是原已准入文件，不偷偷替换成新规划轨迹。
4. 原 OpenArmBackend.open_prepared → ExistingActuators.open → ExistingCommand.gripper → slow_gripper_action。
5. 再读取实际状态，以原 revalidate_motion 检查实际夹爪状态下的已准入路径。
6. 成功才进入既有原preflight、保留参考控制器交接与approach执行。任一步拒绝/失败/不确定，不继续手臂轨迹；不自动重试。

未armed只做文件验证，不实例化ROS组件、不调用开爪。工具schema不变，模型不能指定路径、开度、速度、时长或shell。此模块没有闭爪、抬升或放置执行能力。

代码在独立Adapter目录；原planning port、runtime reader、backend、slow gripper、HardwareHooks、控制器、ACM/门限均未编辑。依赖原ROS服务/场景和先前已准备成功的程序包；缺少服务或准备失败不能通过此接线跳过。

## 当前验收状态

- 224项自动化测试通过，15.67s。新增12项均为Mock/临时文件编排测试；原stdio集成测试仍运行。见 acceptance/new_trial_20261202_1504/opening_regression_bound.txt。
- 覆盖：实测反馈复核、原准备/校验失败不调用开爪、开爪未知不进入手臂交接、驱动改变、旧包行为、hash/身份/目标绑定、一次领取及disarmed。
- 新接线真机开爪：NOT VERIFIED，尚无有效新程序技能包；没有通过新分支发送动作。
- 最新已有实时俯视候选仍未通过IK/碰撞，不能把此接线的单元测试说成解决了其几何/路径问题。
- 驱动85735/Bridge85937最后复查仍运行，health joint_state_fresh=true。当前新下垂参考保持，无任务运动。

下一步：复用原完整准备入口生成本轮新技能包；如准备通过，程序绑定此可选步骤，再由真实Codex通过MCP进行监督验收。原数值设置及执行规则不变。此文档不是碰撞豁免或绕过原准入的授权。

## 观察位阶段修复后

armed approach还必须绑定已确认的观察位执行回执与新D435局部目标判断。只有D415全局几何或纯预览不能直接生成/执行抓取准备包。该约束来自原Skill Graph的global/local顺序，详见acceptance/observation_workflow_repair_20261202/REPORT.md。
