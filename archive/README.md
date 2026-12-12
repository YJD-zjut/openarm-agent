# 迁移和归档索引

2026-12-12，生产仓库 YJD-zjut/openarm-agent，原分支 feature/embodiment-aware-grasp-v3 和远端均为 d7fc42d696b766bfbb1dc9ede342adb9714db449。新分支 refactor/rua-v3。工作目录在 /home/yjd，检查宿主机未发现运行中的 OpenArm、ROS2 或指向旧工程的进程目录。原 22 GB 工程由 openarm_skill_graph_demo 同盘改名为 openarm_rua，未建旧入口链接。external/openarm_agent 隶属根仓库。三份独立上游 Git 副本保留在 results/mit_diagnosis_20261109/upstream_source_audit。

| 分类 | 内容及处理 |
|---|---|
| 生产 | integrations/codex_openarm_mcp 的 bin、src、execution_worker、state_sidecar、planning_worker、perception_worker，config、选用的 scripts、src、external 和现场 runtime/services。执行器依赖未跟踪的 generated、baselines、acceptance 和 results，禁止按目录统一清理 |
| 复用 | src/controllers、planning、scene、task_runtime 的 MoveIt 端口和被动读取，external/openarm_agent 的 schemas、observation_client、action_evidence。保留旧抓取、退让与单项动作 |
| 研究 | tests、offline、诊断脚本、research、docs/v25*、experiments、exports、v2_preflight_review_20261207，维持原始引用 |
| 历史 | docs/openarm_history 保存迁移前 README 和 AGENTS。archive/exports 收纳五个原根目录压缩包，文件名及哈希见 exports/SHA256SUMS。解包目录原位保留。src/main.py、config/skill_graph.yaml、src/skill_graph.py、旧 executors/evaluators、external 下 skill_graph.py 与 mock/visual_task、src/task_runtime/session.py 保留旧测试和回放导入路径，属于原位归档 |
| 科研原件 | raw_data、logs、runs、datasets、backups、results、config/calibration、baselines、runtime/evidence 保留。102 个指向旧路径的历史结果链接保留原文，查阅时按根映射定位。旧回执及路径不得重放 |
| 可再生 | .pytest_cache、__pycache__、一般 build/log。勿将 install、generated、部署库、保留指令文件或哈希清单当缓存 |
| 待核 | external/openarm_export_final、模型副本、无法判定用途的早期脚本和旧 generated 构建树。未迁移其全部历史构建缓存。恢复旧版本前独立核验 |

迁移前生产无跟踪文件改动。原有六个诊断 CSV、experiments、exports、预审目录未纳入提交。实验主工作树的 EXPERIMENT_INDEX.json 和 E3-002 未改动。独立稀疏工作树 /home/yjd/RUA-v3-review 从 bf8e322 建立。

本机私有基线 ~/rua-migration 下有 head、status、ignored、original 和归档哈希。original 保存改前本机文件，并非全盘备份。路径更新覆盖用户 systemd、现场服务脚本、Codex 信任路径和专用配置、venv 入口与 editable 路径、ROS 安装脚本、当前驱动启动清单和配置。因 YAML 重力模型绝对路径改变，配置摘要由 c718ea84… 更新为 ad3da4dc…，驱动库、模型、控制参数及源文件未重签。已重载服务定义，未启动。ROS 包前缀已解析到新根。旧 openarm_ws/openarm_skill_graph_demo 是独立历史副本。

回退时先停止实验并隔离执行，保存新增数据和当前配置。代码对比可用 git worktree 在独立目录检出 d7fc42d。整站回退需核对无服务占用、原路径空闲，反向迁移目录和压缩包、按差异恢复私有备份、重载用户单元并重新核验。不要覆盖新增凭据或仅切分支后上电。
