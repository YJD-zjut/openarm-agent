# Stage 3.4：只读 Skill Graph 与提案验证

本阶段只产生、校验提案，不执行技能，也不把校验通过解释为执行授权。
默认无参数启动仍是原两个自检工具；`--bridge` 仍为原七工具。
`--bridge --skills` 增加两个技能工具；额外 `--replay` 增加固定历史回放工具。
官方 SDK、stdio 和原进程审计边界继续使用，未引入另一个模型决策循环。

## 实际调用关系

```text
Codex OpenArm Profile → MCP stdio Server
  ├─ 原 ObservationTools → 固定 loopback GET → 原只读 RobotBridge
  ├─ SkillReader → 原 skill_graph.grasp_cycle_choices / grasp_admission
  │                → SnapshotStore（只读副本）
  └─ ReplayReader → 固定封存文件白名单 → 原 RGB-D decoder → SnapshotStore
```

只在安装审计钩子前预加载原 `skill_graph`、`schemas` 纯模块，检查实际文件位置。
不导入 GPTBackend、Agent、SkillExecutor、task_runtime.executor 或 ROS 控制模块。
原 `available` 是 Mock 图谱，`validate_visual_request` 是 simulation-only 检查，
本阶段没有将它们冒充真机技能准入。

原 `manipulation_choices` 的调用方是 `src/task_runtime/session.py:TaskSession.choices`；
它属于另一个离线候选 whole-skill 会话。Journal 构造、TaskSession.step、真实
executor 和 verify 操作可能写日志、执行动作或更新场景，本次均不调用。
当前接入的是现有 `grasp_cycle_choices` 的只读阶段候选，不声称接入了整个
持久任务循环或搬运/放置执行器。

## 工具

| 名称 | 参数 | 结果 |
|---|---|---|
| get_available_skills | snapshot_id | phase、state_version、每相机 revisions、枚举技能、graph_admitted、available、参数 Schema、不可用原因 |
| validate_skill_proposal | snapshot_id、state_version、source、revisions、skill、parameters | accepted、rejection_reasons；始终 executed=false、execution_authorized=false |
| get_replay_observation | 固定 case_id | 历史双相机或实际已有相机图像、RGB-D 元数据、原始时戳、来源和阶段上下文 |

`registered=true` 的范围明确是现有 Skill enum，不是对真实执行器注册/上线的证明。
`graph_admitted` 来自原函数；`available` 还考虑缓存、数据和本阶段可暴露的参数契约。
没有统一、无副作用的原全技能参数验证器。因此只读适配目前支持 observe_global、
observe_local、stop、verify 的空提案，以及 prepare_grasp 的受限参数投影：
`camera_id=d435`、有序 `bbox_1000`、`semantic_target_id`、`grasp_strategy`。
后者依据 `task_runtime/decider.py`、`geometry.py:SessionGeometry.grasp` 和
`grasp_preparation.py:target_selection` 的已有契约；程序不计算几何或写场景。
其余技能显示契约未暴露，不能误报可用。闭爪提案仍调用原 grasp_admission，
但本阶段没有暴露闭爪参数/执行权限。

拒绝原因包括未注册/阶段不允许、参数不合法、任务版本或 revision 不匹配、
来源不匹配、缓存过期、缺少观测、prepare_grasp 缺少 RGB-D/关节输入。
不允许调用者注入 phase、geometry_ready 或其他“已通过”证据。
提案工具成功返回 `accepted=false` 是正常校验结果，不等于 MCP 通信失败。

## 状态与来源限制

实时输入没有可绑定的持久任务状态读取接口，故新只读提案会话为 global，
目标可见性未知；这不是从机器人姿态推断任务阶段。模型看到目标，也不会
自动把某个几何或执行门槛设成 true。任务阶段从不因提案被接受而推进。
state_version 绑定 snapshot_id 与只读阶段；不是原生产任务 Journal 的 version。
不同 goal 的持久会话绑定尚未实现，不能以当前版本字段声称已解决整个任务状态管理。

回放是人工整理、绑定真实封存文件的阶段夹具，不是当时生产状态机日志的完整恢复：

| case_id | 实际文件目录 | 阶段 / 有证据的状态 |
|---|---|---|
| unobserved | initial_observation | global；未绑定目标可见性，图像本身包含红块 |
| target_identified | initial_observation | local；图像复核可见红块，local_target_visible=true |
| preparation_recorded | pre_execution_refresh | prepared；保留已有 path review，几何未核验；只有 D415 |
| grasp_uncertain | after_completed_closure | closed；候选接触，不等于抓取确认，无新 lift path 准入 |
| lift_verified | after_lift_30mm | verified；依据 full_rgbd_lift_review 的已存验证结论 |

这些事实/阶段在 Adapter 内固定，模型不能自由更改。没有把历史 next_skill、
原提示、标准动作答案或历史 GPT 理由送给模型。lift_verified 中 grasp_confirmed
是任务历史状态，不能由此宣称当前真机正在抓着物体；原离桌结论仍是结合深度的推断。
preparation_recorded 不能被称为“当前几何全部准备完成”的成功样本。
回放保留每相机 revision、时戳、深度原始语义和实际缺失相机；不假装跨相机同步。
当前代码还记录所读 JSON/JPEG/NPY 文件 SHA256；不改封存数据。

## Codex functions.exec 的图像转发

MCP 返回 ImageContent 不等于模型已接收图像。当前 Harness 的 functions.exec
需要显式转发；把整个结果 text(r) 会把图像 Base64 串入文本并增加上下文：

```javascript
const r = await tools.mcp__openarm_readonly__get_robot_snapshot({});
text(r.structuredContent); // 只输出元数据
for (const block of r.content ?? []) {
  if (block.type === "image") image(block);
}
```

工具描述已说明此要求。它是接口使用说明，不是新增 Agent 或修改 Harness。
验收必须检查下一次 Responses 请求确有 image 输入，不能仅按 native MCP 日志
中出现 ImageContent 就判定模型看图成功。早期误判/纯文本转发记录全部保留。

## 环境与配置

沿用独立 Python3.12.13、mcp2.3.0；回放增加可选依赖组 replay（NumPy，环境已安装）。
只在已备份的 ~/.codex/openarm.config.toml 扩充本 MCP 的 args / enabled_tools；
不改 Provider、认证、默认 Plus、node_repl、安全配置、原控制源码或 API Key。

测试应隔离 ROS shell 的 pytest 插件和 PYTHONPATH：

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -I -m pytest -q
```

本轮不需要重现旧沙盒 AnyIO 线程阻塞；真实 stdio 测试可正常启停。
同步 Bridge、回放磁盘读取/解压均在线程中执行，协议循环不执行长阻塞 I/O。

## 验收证据

见 acceptance/stage3_4/REPORT.md、各运行目录的 prompt、answer、summary、
原生 codex_events.jsonl 和 api/response_*.sse。实验脚本 experiments/stage34_acceptance.py
只是固定网关的传输记录器和 CLI 测试驱动：没有高层决策、技能调度、机器人接口或
第二个 GPTBackend；Codex 自己管理上下文和调用工具。它临时覆盖进程内 base_url，
向原 HTTPS 网关转发并保存响应，不持久修改 Provider 或凭据。
不保存请求 Authorization、密钥或完整请求体；记录请求摘要、模型、状态和 usage。
此记录器不由 MCP 服务导入。原生工具日志将 Base64 提取为 JPEG 文件，避免重复大文本。

本轮完成后暂停，不接真机执行或 Stage3.5 规划。
