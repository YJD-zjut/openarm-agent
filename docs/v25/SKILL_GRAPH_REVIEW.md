# Skill Graph：生产职责与Agent自主性

当前真实路径：[integrations/codex_openarm_mcp/src/openarm_mcp/skill_reader.py:16](../../integrations/codex_openarm_mcp/src/openarm_mcp/skill_reader.py#L16)导入并核对external/openarm_agent源位置；[external/openarm_agent/openarm_agent/skill_graph.py:101](../../external/openarm_agent/openarm_agent/skill_graph.py#L101)按phase/evidence返回允许技能；MCP再筛parameter_schema，执行worker独立检查。根config/skill_graph.yaml不是本次生产抓取准入依据。枚举Skill中出现MOVE/PLACE，不代表MCP已经能够执行搬运/放置。

| 职责 | 实际实现 | 必要约束还是可变流程 |
|---|---|---|
| 能力描述 | SkillReader将enum/parameter_schema/registered/available分开 | 有用，但registered只证明枚举；不证明controller在线 |
| 技能选择 | Codex选技能/目标/ROI/策略；continuous_attempt本地固定四段 | 高层仍有决策，但正常动作语法受任务阶段限制 |
| 物理前提 | grasp_admission检查open/readiness/revision；worker实时状态/碰撞/限位 | 保留闭爪证据、反馈/碰撞/已消费包保护；不能删除这些来获得灵活性 |
| 阶段管理 | StageEvidence校验当前driver、reference、receipt；回执推进 | 真实完成不能由模型宣称；阶段词汇和只允许某一顺序是任务设计 |
| 状态绑定 | snapshot/task goal/可见性/current stage token | 引用绑定属程序；视觉判断/意图属Agent，不能静默跨观测继承 |
| 异常恢复 | candidate coverage/reprepare before closure/两种retreat；interruption reconciliation | 已有局部恢复；图不是通用恢复规划器，硬件服务修复不暴露给Agent |
| 执行准入 | SkillPreparation→bundle→guarded executor→claim | 始终独立核验；图允许不等于执行授权 |
| 固定流程 | global→local→approached→aligned→closed→lifted | 是红块抓取会话流程，不是所有机器人任务的物理定律 |

## Agent实际能否重排

可以随时读允许的单/双相机、查看证据，选择候选/策略，证据不足主动观察，沿已有退让分支恢复。不能把observe_local当移动视角。approach只从local/approached准备，visual_align需approached，grasp需aligned，lift需closed。run_attempt仅接受已完成阶段的连续前缀，不能跳过任一中间技能，不能通过换attempt重置物理阶段。固定四段适合作为成熟抓取复合能力，但不应成为未来所有动作唯一语法。

`grasp_cycle_choices`里双相机指定阶段、固定观察位ID、target_id=red_cube、cube50/固定红色分割、仅两指候选携物、有限stage计数都体现当前实验域。两指touch link和支撑离桌规则还有已批准物理语义，不能因“红块专用”直接去掉。

## 实际连续边

成功轮Approach→Visual Align和Visual Align→Grasp需模型审阅；Grasp→Lift由本地证据自动推进，最后仍返回视觉验证。这不是“每阶段均需要GPT”，也不是“完整单次连续抓取已经成功”。关键路径[integrations/codex_openarm_mcp/src/openarm_mcp/continuation_review.py:25](../../integrations/codex_openarm_mcp/src/openarm_mcp/continuation_review.py#L25)仍以固定相机P5/P50/P95落在原目标volume内为非contact条件；夹爪判断在该目标评估通过后进行。本轮不修改该规则。具体某次触发哪一条件要读对应snapshot/frame数值，泛化current_visual_assessment_required不能定位是哪一项，不能据此自动放行。

## 重新定位建议（待负责人决定）

把图保留为可选能力说明、建议序列和真实阶段摘要；通用基础动作由当前反馈、轨迹、碰撞、硬件保护独立准入，不应要求先虚构红块阶段。成熟四段抓取继续可用，Agent可选择不同粒度。先选择一个确有任务需求的基础能力（例如受保护相对末端运动或独立夹爪操作）再设计最小接口，不本轮批量扩张工具。

这涉及改变“无模型坐标命令”的历史项目规则和动作权限，**本轮不实施**。不删除Skill Graph，不新建替代状态机。物理阶段证据/执行身份与任务流程解耦的价值应由未预定义操作的对照实验验证，而非只看工具调用数。
