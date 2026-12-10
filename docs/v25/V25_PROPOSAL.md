# V2.5：最小优化与待决策项

## 已完成的局部修改

1. `GraspPreview.schema/_call`：auto使用独立camera_regions，不再无意义要求顶层bbox_1000。单相机仍必需ROI；auto支撑区禁止共享顶层像素是原dual()规则，现在Schema表达一致。保留旧auto顶层bbox兼容但不使用它，不推断跨相机ROI。对应两轮call11/12。
2. `server.create_server/list_tools`：明确task_constraints={"face_pairs":["major","minor"]}，指出不是permitted_face_pairs，明确auto ROI/支撑区放置。未加入别名或默认物理判断。对应两轮call3和预览重试。
3. `server.prepare_stage`：透传error.code/message到failure_type/next_step，保留preparation原结果。对应invalid_arguments/fresh_local_assessment_required/preview_required/recovery_context_changed被generic掩盖。不自动重新观察、不发重试运动。

生产源仅server.py、grasp_preview.py两个文件。新增5个有效测试案例（2个独立ROI测试、已有MCP拒绝测试新增3个参数场景，含原worker字符串错误格式）。无新MCP工具/类/配置/状态机/进程，无运动阈值改变；减少一个冗余字段要求，未增加运行时准入。auto Schema的支撑字段限制等同已有实现，非新保护。

## 优先优化清单与取舍

| 优先 | 对应真实问题 | 最小方案 | 代价/授权边界 |
|---|---|---|---|
| 先验收已做修复 | 同样参数错误两轮重现、generic failure | 当前三个局部修复固定版本重跑 | 不改变Agent目标/视觉决策权；等待现场授权 |
| 下一步候选：执行身份内部化 | S call17漏抄26字符ID | 保留持久identity/claim；启动时由Harness生成身份，查询使用返回handle或当前唯一active；显式原ID仍支持 | 必须定义客户端重提交流程：遗漏身份不能导致新任务重播。工具结构/状态语义改变，待负责人决定；本轮不做 |
| 下一步候选：统一观测上下文绑定 | S call14/15后需call19重建task_context，F/S fresh_local错误 | 单工具允许Agent同时提交当前目标视觉评估和意图，程序一次绑定snapshot/stage/preview；原独立查询保留 | 不继承旧truth、不猜目标、不跨相机ROI；现有唯一引用可自动关联，多目标歧义显式选择；待决 |
| 下一步候选：简洁工具说明 | 工具namespace约322KB、重复规则，具体Token比例未测 | 提炼输入契约/示例/失败语义，详细控制诊断按需读取；保留视觉证据和操作历史 | 不以减少智能推理为指标；改prompt后独立对照，待决 |
| 下一步候选：能力粒度 | Agent不能直接选择通用末端/单独夹爪动作 | 保留成熟grasp attempt，按任务需求增加一个原执行器可支持的基础动作接口 | 坐标/任务约束/权限是科研路线选择，先由负责人选范围，不本轮新增 |
| 保留证据语义 | 模型成功、独立验证uncertain | receipt区分contact_candidate/motion/object evidence/operator annotation；详细轨迹外存 | 不以FK或模型判断填独立真值，不新建物体世界模型 |

## 不应立即改动的部分

缺失外参不能自动设置verified，也不能默认为历史标定许可；opening失败不能自动重启控制器；未知执行状态不可生成新包重放。独立视觉uncertain需要按真实证据研究，不能作为本轮接口“修复”。候选搜索已经有3/72准备和真机证据，不再开发Level3或新算法。速度、等待、碰撞规则、控制器和JTC不改。

## 研究参考：论文原文与项目推断分开

以下只采用原文支持的有限结论，不将模拟成绩当本项目真机结果。

- [X-Harness / Toward Agentic Robotics, arXiv2611.34778v2](https://arxiv.org/abs/2611.34778v2)：原文关注“when to involve the VLM at test time”，并跨VLM与VLA/WAM做控制研究。项目推断：按具体能力/异常选择介入粒度，而非固定每步GPT；本项目没有VLA，本轮不引入其框架。
- [JustRUA, arXiv2611.16009](https://arxiv.org/abs/2611.16009)：原文提到“keeps the full episode history”，以同框架分解Harness、接口、经验、几何因素。项目推断：保留有效任务历史及视觉证据，不能把最少Token当最优；单变量对照比盲目删上下文更可信。
- [RobotUse, arXiv2610.04929v2](https://arxiv.org/abs/2610.04929v2)：原文“Agents visually select targets and poses”，backend处理geometry/planning/control，同时使用subagents/playbook。项目推断：将工程ID与计算从模型任务推理剥离；不是采用其多Agent，本轮明确不引入。
- [Neso, arXiv2612.02557](https://arxiv.org/abs/2612.02557)：原文使用“verifiable task progress”应对稀疏奖励，属于RL训练研究，包含OpenARM实测。项目推断：区分动作完成和物体任务进度，现有数据应保留可验证层级；不由此推导必须训练RL或添加新准入条件。

以上正文引文每篇少于25英文单词。原文方案/实验域与本项目推断分列，未做跨论文不公平速度比较。不增加不直接相关论文或新技术路线。

## 下一轮真机对照（尚未开展）

固定 `4c92825` 对照本次提交，只改变两个接口文件；保持GPT/low、模型配置、初始化观察位、方块尺寸和场景、原保护/碰撞/搜索、操作者监督相同。先确认现有夹爪服务及场景可用，不在计时期间排障或改代码。现场授权后，用同一条自然语言抓取抬升任务，不提供候选ID或角度。

首要指标：参数纠错次数、具体失败返回、MCP/用量事件、缓存/未缓存输入、模型主动决策原因、外部干预次数、完整物体抓取结果。分开记录初始工程排障、任务运行、Agent非MCP、真正控制运动与视觉验证。至少保留成功/失败全部记录；对照顺序/方块位置由操作者记录，不预设速度提升。

本次不能仅因ROI错误消失就声明单指令自主成功；也不因模型多观察/策略分析而判低效。若可恢复错误仍使Agent停止，记录原具体错误与其决策，再决定身份/上下文改造，避免同时改变多个变量。

## 离线证据与复现

本轮Schema/真实MCP dispatcher/RunContext/AttemptJobs/视觉transition/SkillReader与ObservationTools回归，准备和执行为mock/stub或封存RGB-D replay，没有ROS运动。第一次pytest被环境自动载入ROS launch_testing缺lark阻断，未执行测试；随后仅禁用无关pytest插件，不安装/改动ROS依赖。

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 integrations/codex_openarm_mcp/.venv/bin/python -m pytest \
 integrations/codex_openarm_mcp/tests/test_grasp_preview.py \
 integrations/codex_openarm_mcp/tests/test_dual_camera_preview.py \
 integrations/codex_openarm_mcp/tests/test_attempt_mcp.py \
 integrations/codex_openarm_mcp/tests/test_aplus.py \
 integrations/codex_openarm_mcp/tests/test_attempt_jobs.py \
 integrations/codex_openarm_mcp/tests/test_continuation_review.py \
 integrations/codex_openarm_mcp/tests/test_live_task_binding.py \
 integrations/codex_openarm_mcp/tests/test_skill_reader.py \
 integrations/codex_openarm_mcp/tests/test_observation_tools.py \
 integrations/codex_openarm_mcp/tests/test_continuous_attempt.py -q

PYTHONPATH=integrations/codex_openarm_mcp/src \
 integrations/codex_openarm_mcp/.venv/bin/python docs/v25/audit_evidence.py \
 --archive /home/yjd/RUA-experiments
```

可选--raw-session仅导出结构字节/图像计数，不导出原文或凭据。归档输入不变，输出只写docs/v25。测试最终数值见[evidence/TEST_RESULTS.txt](evidence/TEST_RESULTS.txt)。关键diff见[evidence/interface_changes.patch](evidence/interface_changes.patch)。最终Commit由Git提交对象确定；不在提交内写自身hash造成自引用。
