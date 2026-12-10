# RUA V2.5 真机能力验证前：携物回执专项修复

本轮起始版本 `daf96db911a58c515c82d0d397175350f132b60f`。操作者报告机械臂下垂、未上电。本轮没有启动驱动、ROS节点或机器人动作，没有删除锁/场景、伪造回执或修改控制参数。尚无E1—E4真机结果。

## 已证实的问题

1. `basic_actions.perform()`只在Agent声明candidate/holding时要求附着物；并未使用刚完成独立闭爪的真实contact_candidate回执。因此，错误empty声明可以走空爪规划。
2. 显式历史Snapshot只检查source=robot_bridge，没有核对它是否早于最新物理操作；仍可用于后续动作。
3. release_pending既受普通阶段回执时间影响，也受empty/没有附着影响；较新的观察位回执不等于完成释放核验。原初始化/执行入口也没有共同检查这个事实。

这些是生产源码/合成回执对照证实的接口与回执衔接缺口，不是本轮新发生的真机事故。

## 最小修改

- 复用StageEvidence，读取既有marker和对应result.json，核对原hash、driver、status。接触事实来自真实执行回执，不来自模型的empty/holding文本。
- contact_candidate在后续非夹爪动作的原回执中继续保留为`contact_candidate_pending`。没有适用附着几何时，空爪声明不能绕过携物准备；仍不把candidate当confirmed holding，不猜物体尺寸或姿态。
- 基础动作使用已选Snapshot的原始`image.received_unix_ns`与最新实际操作的`completed_unix_ns`比较。它们均为host Unix时间，不与相机硬件时间混算。历史图像仍可读；物理动作不能引用发生在上一动作之前的视觉判断。没有新增年龄阈值或稳定等待。
- 新观测、适用附着几何和原规划条件满足的携物正例仍可继续。普通目标推理、策略选择、两指/碰撞检查和Agent决策权保留。
- 开爪实际回执可以终止“夹爪仍保持候选接触”的假设，但不能证明物体已落稳；即使Agent错误声明empty，先前接触证据也会使释放仍被记录为release_pending。
- release_pending不再因较新的普通观察/到位回执或empty声明消失。原观察位准备、guarded runner和continuation runner复用同一StageEvidence检查，不新增独立安全服务、世界模型或恢复状态机。
- 未知物理操作仍不能从其他入口重新派发运动。原控制器、力/速度/关节限制、ACM、碰撞规则和候选算法不变。

实际源码：

- `integrations/codex_openarm_mcp/execution_worker/basic_actions.py::perform/run/hardware`
- `integrations/codex_openarm_mcp/src/openarm_mcp/stage_evidence.py::general_record/require_resolved_release/general`
- `execution_worker/observation_pose.py::prepare_bundle`
- `execution_worker/runner.py::run`
- `execution_worker/continuation.py::run`

无新MCP工具、输入参数、进程、控制阈值或人工逐动作审批。新字段是现有回执中的接触事实延续，不是新的任务阶段。

## 源码对照结果

[RECEIPT_REPLAY.json](RECEIPT_REPLAY.json)由实际daf96db旧函数与本次函数运行同一组**合成事件、模拟MoveIt/执行端**得到，不是物理抓取实验。

| 场景 | daf96db模拟执行调用 | 修复后模拟执行调用 | 修复后结果 |
|---|---:|---:|---|
| contact_candidate后错误empty、无附着 | 1 | 0 | carried_geometry_missing |
| release_pending后较新普通回执、empty/无附着 | 1 | 0 | release_scene_reconciliation_required |
| 附着存在但提交动作前旧Snapshot | 1 | 0 | observation_predates_physical_operation |
| 接触证据、有效附着及新观测 | 1 | 1 | 原准备/执行流程继续，grasp_confirmed仍false |

复现：

```bash
PYTHONPATH="$PWD/src:$PWD/external/openarm_agent:$PWD/integrations/codex_openarm_mcp/src" \
  integrations/codex_openarm_mcp/.venv/bin/python docs/v25_validation/replay_receipt_cases.py
```

定向回归见 [TARGETED_TESTS.txt](TARGETED_TESTS.txt)；完整适配器回归见 [ADAPTER_REGRESSION.txt](ADAPTER_REGRESSION.txt)。使用真实生产函数和回执hash代码，规划/actuator/ROS为fixture，真实场景碰撞和机器人运动未验证。旧测试中两个不完整fixture已补充实际必须的driver/revision字段，没有删除断言或放宽物理检查。

## 剩余边界

本轮没有开发通用释放后的世界物体重建/确认接口。release_pending不能靠删文件、普通观察位回执或模型empty文字解除；需要真实物体观测及原SceneManager/场景核验语义。没有现成足够证据时应记录阻塞，不宣称已解决。这一边界与E4暂不开展释放后搬运的范围一致。

不能由这些离线测试推断当前机械臂空爪、控制权正确、夹爪服务在线、标定有效或通用动作真机成功。上电后都需根据当前真实反馈和场景核对；不能复用本测试数值/轨迹。

## E1—E4现场计划（未执行）

- **E1**：保留3e17b3b局部修复基线和487a4f8 V2.5-A；条件允许各开展普通红块抓取抬升对照。启动/观察位初始化另记，任务只提供自然语言，不给候选ID/姿态。相同模型low、物体/配置/约束，正常任务期间不改代码。
- **E2**：加载本次携物修复后的B提交，读取当前反馈、双图、夹爪Action、控制器、PlanningScene/ACM/附着。操作者确认空爪及现场授权后，Agent选择适用的Base/TCP平移、旋转、组合和夹爪动作。按现场当前状态新规划，不重放离线输入。任一异常保留现场及结果，未知不重播。
- **E3**：仅在基础动作通过真实验收后，交给同一原生Agent自主观察任务；不写专用主动观察脚本或给具体坐标/动作序列。保存前后目标可见性、遮挡、深度质量、几何与决策。
- **E4**：基础验收和本次携物核查通过后，成熟抓取/实际Lift接通用相对运动，在桌面上方保持持有。必须保留当前真实适用附着几何；不做尚未解决场景更新的释放后搬运。

每轮开始前取得操作者现场授权；同一已授权范围内不逐技能重复确认。当前未上电，不自动启动实验。

## 归档口径

不提前创建已开始trial或填入成功指标。真实实验启动后独立编号归档到RUA-experiments，包含精确运行/加载源码hash、模型、原始请求/图像/深度、规划/轨迹、CAN/ROS/夹爪、场景、用量/时间和外部干预。动作完成、物体结果、Agent自主完成、操作者标注与独立定量验证分列。

本轮只有软件核查和离线回归，实验数据仓库保持原`634d0325b47e59baa2eddf6d5d763b9f75de8d60`，没有伪造新真机数据或实验Commit。
