# Simulation V0.2 handover

工作限 simulation。保留 V0.1 提交 1aa4a19 和实验 86d6e11。请勿把开发文档、评分或真值放进模型上下文。ROS_DOMAIN_ID 187 仅作额外隔离，无 ROS 节点和真机转发。agent.local 仅访问本地 11439。

先读 README、TOOL_CONTRACT、两个 PROTOCOL。研究入口是 study.py。agent.py 旧接口仍可运行，不是本轮条件。正式运行保留每会话 runs/UUID，独立汇总、回放、标注后存入私有实验分支 research/rua-mujoco-v0.2 的 research/mujoco/desktop_02。原始请求含图像和模型输出，禁止公开。冻结后仅给 sim 添加 summarize 入口、修正单独 viewer 的接触白名单，未改变研究代码路径。

已跑空爪、持物组合运动、悬空拒绝、下放与撤离。开发区与正式 S09 共享放置区，不属于未见位置验证。请从私有报告核对正式分母。下一轮优先补全独立未见区域、固定视角消融、物理遮挡、逐例重复、不同初始构型及独立加载碰撞挑战。未验证连续碰撞安全、真实触觉或现实迁移。不要仅凭闭爪或回执评分。

## V0.3
Use branch feature/rua-mujoco-v0.3. Entry points research.py, cartesian.py, restore.py, formal03.py. Study profiles and stopping rules are in the frozen protocols. Raw private runs belong under research/mujoco/desktop_03. Never overwrite source runs, substitute replay success for agent completion, or feed evaluation into decisions. Check prefix.json, events.json and history.json before interpreting a recovered session. Keep developer settings and answers out of prompts.

## V0.4
feature/rua-mujoco-v0.4. Review formal04.py, trial04.py, evidence04.py, timing04.py, score04.py and judge04.py. Never expose window.json or truth04.json. AEG comparisons, primitive and transfer tasks and short frozen judgments have separate denominators. Resume with the same revision; verify each indexed run has events and completed files. An interrupted slot must remain in the denominator. Archive only to private research/mujoco/desktop_04. Do not inject these instructions into model sessions.
