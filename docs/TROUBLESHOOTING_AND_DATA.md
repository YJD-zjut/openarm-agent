# 故障诊断、实验数据与会话恢复
2026-12-12｜开发说明。先读 AGENTS.md 和 [运行手册](REAL_ROBOT_RUNBOOK.md)，当前实时状态必须重新获取。

## 1. 排障顺序
从只读证据逐层排查：现场与授权 → CAN/封存驱动及保持 → 控制器与新鲜关节 → MoveIt/场景 → 相机/Bridge → MCP/profile → Agent 决策 → 任务结果。不要用重启全部组件代替定位问题；不要以关闭防护、放宽阈值或自动重试换取通过。
| 问题 | 优先核查 | 禁止/限制 |
|---|---|---|
| Codex 更换账号、断线、卡住 | 独立服务状态、旧 tmux 会话、待定 operation、工作树和最近交接 | 不因会话变化重启驱动，不复用旧动作 |
| 找不到 MCP 或只有自检工具 | 当前 profile、解释器、工具注册、Bridge 健康、旧路径 | 不直接裸 ROS/CAN 执行 |
| 相机无帧/仅 RGB | SDK 枚举身份、相机占用、Bridge 日志、新鲜关节及配对 | 不将 USB 描述符当 SDK 序列号，不用历史图冒充当前 |
| ROS Python 导入失败 | Humble 环境、正确解释器、实际 overlay | 不在系统环境盲装依赖 |
| 感知缓慢/碎片多 | segment_many 适用性、输入帧身份、模型启动和掩码截断 | 不把 Mask IoU 一致性当准确率 |
| 跨相机定位差 | 对应物体、时间配对、有效深度、外参与 FK、独立参考 | 不直接平均两视角，不随意重标定 |
| 规划/碰撞超时 | 具体服务、场景版本、实际状态、日志与耗时 | 不推断可行/不可行，不放宽保护 |
| 回执冲突/执行结果缺失 | bundle、operation、进程状态、实际保持参考、现场确认 | 可能部分运动；禁止自动重试或重放 |
| 闭爪未确认 | 夹爪实际反馈、双视角、物体证据 | 不把闭合或电机状态当成功抓取 |
| 磁盘不足 | df、目录容量、已有归档与可再生缓存的边界 | 不删除 generated/install/baselines/原始证据 |

## 2. 故障记录
记录首次出现的时间、版本、运行模式、实际返回、发生前后状态、证据路径、已尝试的只读检查、未知项及下一步。明确是软件回归、感知/坐标、规划、控制、设备、模型决策、环境结果还是无法归因；不凭单一症状归因。修改前保存原失败证据；最小修复先做离线对照和回归，真机重新验证须有本轮授权。

## 3. 实验归档
以私有 RUA-experiments 为长期证据仓库。使用该仓库 README、EXPERIMENT_INDEX.json 及已有目录约定；新归档不覆盖成功、失败或辅助运行。分开保存原始 RGB-D/关节/回执、结构化解析、独立评分及报告。每轮记录唯一 ID、代码完整 SHA、配置版本、原始文件散列、缺失证据、时间、是否人工介入、失败/未完成；报告区分离线、回放、仿真与真机。不把同一历史场景重复算成独立真机样本，不上传凭据、私有配置或模型权重。详细交接模板见 [EXPERIMENT_HANDOVER.md](EXPERIMENT_HANDOVER.md)。

## 4. 换会话恢复原则
若仅为开发任务，使用只读 Git/环境核对并读最新交接；无需完整历史聊天。若接管正在进行的真实实验，首先由现场人员确认当前身体及负载状态，再核实旧 operation 和保持参考；未知操作不得重放。若不能证实安全可继续，保持阻塞并请求现场确认。无新运动授权则停留在只读排查。完成本轮更新最新交接指针，保留原始实验档案。不要为了让接管更方便而将任务答案或完整历史日志注入机器人 Agent。

## 5. 已定位案例与复核入口（2026-12-12）

| 现场现象或历史样本 | 证据与处置 |
|---|---|
| 启动器存在，Codex 不能启动 | 旧 ~/.npm-global/bin/codex 缺失，正式 launcher 已改用 /usr/bin/codex。升级后先单独运行 openarm-experiment --check 复核 CLI、profile 和工具。API 文本成功不能验收此链。tmux 默认 socket 看不到专用会话，用 openarm-session list-sessions |
| startup 显示 inactive 或旧日志写着 STARTUP_PASS | oneshot 正常退出也会 inactive。核对本次单元结果、时间、PID、保持门、静态复核、JTC 及参考归属。日志追加写入，历史旧根路径按原记录保留。不要重复激活 |
| 关节新鲜但没有配对深度 | /health 只检查关节。核对 global_rgbd 和 local_rgbd 两条路由、设备占用、时间域和配对。12 月 10 日 Bridge 两路均有 HTTP 200，不代表现在有效。腕部无配对状态不能推导 Base 点 |
| MoveIt 启动后基础动作被拒 | 对照保护物几何和附着位置，先查服务域及读回。观察位准备有写入副作用。不要复用旧 setup_planning 脚本或清空场景。12 月 10 日末尾 move_group 有 exit code 1，停机原因待核，不算成功关停 |
| 历史 general 包日志重名 | 私有 actions.jsonl 中一例 File exists，缺最终 TCP。交接和位姿日志已区分，V3.1 拒绝旧结果。保留冲突文件和 claim，不能删文件后补跑 |
| correction_collision_check_timeout | 历史一例存在部分运动可能，末端残差 21.33 mm。查 execution_feedback.evidence、已完成阶段、现场实测和保持参考。超时根因未定，无自动重试或放宽依据 |
| MCP 离线回归找不到 rclpy | 系统 Python 子进程需要 Humble，按部署说明在子 shell 加载。moveit_msgs 序列化曾在系统 Python 单独通过，不在 MCP venv 强装 ROS |
| E3 未移动 | 历史两次未发运动请求。先看条件任务、视角证据、工具注册和参数，再看是否有规划或执行拒绝。不要归因为碰撞或预设阶段。新实验分别计信息不足未调整和信息充分仍多动 |

现场只读索引见[手册](REAL_ROBOT_RUNBOOK.md)。诊断先按实验和操作 ID 定位日志时段，记录原始失败及缺失字段。严禁向公开仓库复制服务环境、完整终端输出、原始图像或带认证内容的响应。

## 6. 保护场景异常

适配器 runtime/protected_scene 每次生成独立目录，保存 result.json 以及执行到相应步骤时的 before.json、intent.json、after.json。配置摘要失败发生在创建目录之前。未获确认、部分更新、超时和回读不一致均可能已改变场景。不得自动再发、回滚或清除 runtime/attempts/scene_maintenance.json。默认检查仍可独立读回，maintenance_pending=true 即使几何匹配也保持阻塞。由现场负责人核对原服务请求已结束、实际物体和附着、前后场景与规划有效性，归档原始记录后单独审批维护解锁。scene.lock 是文件锁载体，不能仅凭文件存在判定忙碌。域 73 的记录在 runtime/isolated73 下，与生产分开。

2026-12-12 原位启动失败于 watch_encoder_static_candidate.py 的 sealed_files 检查。迁移时旧观察器 YAML 和新驱动 YAML 原先内容相同，迁移仅更新后者路径，摘要误同步。已逐项核对迁移前 172 条记录，仅恢复旧观察器对应的备份摘要，控制配置未变。check_deployment.py 增加全量 sealed_files 预查。保持检查独立通过不等于已完成参考绑定，不能手工补签或在 active 状态重新使能。

Live 01 E1 001 站端场景 verified 与 Agent 未确认可同时成立。对照私有 d1a8653 的独立回读和 MCP 工具记录，区分未获得证据、检查失败、规划拒绝。不要据 Agent 表述重复恢复已存在的保护物。

E1-002 的首个修正点查询发出约 100 ms 后，move_group 报 failed to send response to /check_state_validity，客户端 3 s 后超时。不要据此断言物理碰撞或简单提高等待值。规划起点对应 wire_q，解释实测方向必须另取 actual_reference_tcp。专用事后复核 capture 返回 ndarray 和 list，现统一校验并记录七轴数值。review_only 使用独立时间目录，原 100 ms 新鲜度与碰撞检查均保留。过期反馈不得用于对账。详见私有 9ec2797。

E1-002 的服务端报错行对应本站 [rmw_fastrtps 6.2.10 响应端匹配等待](https://github.com/ros2/rmw_fastrtps/blob/6.2.10/rmw_fastrtps_shared_cpp/src/rmw_response.cpp#L129-L157)。服务发现不保证应答端完成匹配。E1-003 的 12 次只读冷客户端探针通过，正式首请求 824 ms，773 点全过。未改超时，未复现不代表修复。再次遇到时对齐 sent_unix_ns、服务端错误行、客户端回执和实际执行阶段，不重放运动。

新实验首次无参数 get_operation_status 可能返回 attempt_not_found。AttemptJobs.current_identity 先查共享 active.json，再查本任务 current.json。E1-004 两者均不存在，独立核对 E1-003 为 finished/succeeded。显式 ID 查无记录或预期有动作却无回执时不能据此推定已完成。

E1-006 操作 1 在规划前置校验被拒。邻近实测起点离线计算 +2° 时残差约 0.0722°，可满足 bounded_reference 的 0.1° 但不满足 _validated_endpoint 的 0.0011 rad。核对求解器与执行器精度契约，保留原准入。独立夹爪的 motion_completed 仅反映位姿分支，应查专项回执及滑块和视觉。

### moveit_and_pose6d_goal_mismatch
先核对操作身份和 motion_attempted。查看 planning 下的 endpoint_*.json，区分 IK 终点超差与执行器对实际规划末点的独立检查。前者在精修或拒绝时记录位置 mm、姿态 rad 和求解过程。后者需对照 plan 与 goal。历史缺文件不能单独证明拒绝环节。禁止用到位阈值替代规划一致性检查。
