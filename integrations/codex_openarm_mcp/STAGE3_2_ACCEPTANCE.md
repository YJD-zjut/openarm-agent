# Stage 3.2 验收 — 2026-12-01

**后续更新：用户授权原右臂启动后，真实双相机 RGB-D、内参、关节、Snapshot
配对和 Bridge 断连恢复均已通过。见 [最新真实验收](LIVE_20261201.md)。**

以下保留为驱动/Bridge 尚未恢复时的首次验收记录，不代表最新运行状态。

## 结论

**观测适配开发及离线验收完成；真实机器人数据链路未验收通过。**
实际环境未发现 loopback 18765 监听、匹配的 Bridge 进程或 SSH 转发。
有限真实 MCP 请求均得到 `bridge_unavailable`，未返回伪造图像、深度或关节。
没有启动或停止 Bridge/SSH/ROS/相机/驱动，没有机器人运动、CAN 写入或 GPT 调用。

## 创建和修改的内容

全部变更限定在 `integrations/codex_openarm_mcp/`。

新增实现：

- `src/openarm_mcp/bridge_reader.py`
- `src/openarm_mcp/observation_decode.py`
- `src/openarm_mcp/snapshot_store.py`
- `src/openarm_mcp/observation_tools.py`
- `verify_live_readonly.py`（显式运行的有限只读验收脚本，不属于 pytest 默认测试）

新增测试：`test_bridge_reader.py`、`test_snapshot_store.py`、
`test_observation_tools.py`、`test_observation_stdio.py`、
`test_bridge_transport_integration.py`、`test_scoped_boundary.py`。

修改：Server 注册/线程调度、配置的显式 bridge 开关、审计的固定 loopback 请求作用域、
原静态测试的按模块导入白名单、依赖/配置示例和文档。
原 3.1 的 47 个测试用例仍在执行；默认自检模式仍只暴露两个工具。
静态导入白名单仅按本轮批准范围扩展，动作模块和任意请求仍拒绝。

## 环境与依赖

- 独立 Python 3.12.13；系统 Python/ROS2 环境未改变。
- MCP 2.3.0、AnyIO 4.16.0、Pillow 12.3.0、pytest 9.2.0。
- NumPy 2.5.5 仅用于测试读取封存深度，不是运行时观测解码依赖。
- `pip check`：No broken requirements found。
- 当前锁文件：`requirements-py312.lock`；原 3.1 锁文件已保留。

## 离线验收（已真实执行）

```bash
.venv/bin/python -I -m pytest -q --junitxml=acceptance/stage3_2/offline.junit.xml
```

最终结果：**102 passed in 7.24s**，无失败/跳过。包括原 47 项及新增 55 项。
逐项记录见 `acceptance/stage3_2/offline.junit.xml`。

| 类别 | 实际执行内容 | 状态 |
|---|---|---|
| Mock HTTP | 固定 GET、非法路由/非 GET、连接失败/超时、重定向、内容类型/编码、长度与流式限长、截断、JSON 错误 | 通过 |
| Mock 组件数据 | JPEG 解码、伪装 PNG 拒绝、深度解压/尾随字节/超量拒绝、内参/关节缺失、revision/时间戳异常、部分成功 | 通过 |
| Snapshot | ID 复读、字节引用复用、独立 revision、过期标记、数量和内存淘汰、非法资源拒绝 | 通过 |
| 真实本地 HTTP，Mock 内容 | 随机测试端口上的 HTTP/1.0 服务器；连续三次读取与连接关闭 | 通过，不是真实 Bridge |
| 真实 MCP 管道，Mock reader | 发现七工具、图片内容、深度二进制资源、缓存复读、非法参数/动作拒绝 | 通过，不是真机数据 |
| 封存回放 | 11 月 30 日 after_completed_closure 的 D415/D435 JPEG、`.npy` 深度、内参与关节；原解码器解出的 bytes 与封存数据一致 | 通过，source=historical_replay |
| 安全与异步 | 默认网络拒绝、作用域外/其他地址端口/DNS/CAN/子进程/动作导入拒绝；慢 reader 下事件循环继续运行 | 通过 |

本地 Mock HTTP 测试只在测试代码中替换连接工厂；生产地址/端口仍固定且无法从
工具或配置改变。审计作用域探针使用合成 audit 事件，不发真实网络或 CAN 请求。

## 真实只读链路尝试

命令：`.venv/bin/python -I verify_live_readonly.py`。
报告：`acceptance/stage3_2/live_readonly.json`；Server 日志为 `live.stderr.log`。

预检在获准的沙盒外只读执行：进程清单无匹配的 run_readonly_robot_bridge.py 或
18765 SSH 转发；`ss -ltn 'sport = :18765'` 无监听条目。
相机硬件是否上电/可用不能从缺少 Bridge 推断，因此保持 unverified。

实际官方 SDK 客户端连接了生产 MCP Server（启用完整只读审计），发现七工具。
`/health` 不可连接；两轮新 Snapshot 对两相机都记录 `bridge_unavailable`。
各工具复读失败批次时保留明确无效/缺失信息，没有生成图像或深度资源。
未知夹爪工具请求在 Adapter 内拒绝，未转发至任何后端。

| 真实验收项 | 状态 | 原因 |
|---|---|---|
| A D415 图像 | 未验证 | Bridge 不可连接 |
| B D435 图像 | 未验证 | 同上 |
| C RGB-D | 未验证 | 未取得实际帧 |
| D 相机内参 | 未验证 | 未取得实际观测 |
| E 七轴关节及持续更新 | 未验证 | 没有 ROS 观测数据；未启动 ROS 查询 |
| F Snapshot 数据配对 | 未验证 | 没有有效的真实帧可检查 |
| G 连接失败错误处理 | 实际不可连接错误路径通过 | 明确报错且无伪造数据 |
| 运行中人为断线/恢复 | 未验证 | 当前不存在可断开的有效链路；只做了 Mock 异常测试 |

这不是一次真实相机/关节链路成功验收，不计为机器人实验成功率。

## AnyIO 与资源释放

Stage 3.1 的沙盒限制仍可复现：最小 AnyIO 线程读取和本轮异步测试在沙盒内
可能无法唤醒；相同代码在获准的沙盒外通过。准确 syscall 根因未测定。
生产审计钩子从未为了测试通过而关闭；默认 Codex 安全配置未改变。

生产工具使用 `anyio.to_thread.run_sync` 和最多两个 worker，不在协议事件循环
直接运行同步 HTTP/图像解码。慢读取响应性测试通过。连接在成功、错误、超时、
限长和拒绝重定向路径都关闭；实际本地 HTTP/1.0 连续读取测试也通过。

## 保护文件与限制

`protected_files_check.json` 确认以下文件的内容和修改时间均保持不变：
原 Bridge、ObservationClient/RobotSnapshot 等观测模块、SerialChainKinematics、
默认 Codex 配置、auth.json、OpenArm Profile、凭据脚本和原密钥文件。
密钥未写入 Adapter 配置或日志；未开发 Token/计费统计模块。

当前限制：

- 真实 Bridge 数据验收尚未完成；没有自动重启服务或创建 SSH。
- reader 依赖当前 checkout 中固定位置的原观测模块，独立部署时需保留此来源。
- 没有独立关节端点；相机/观测不可用时关节也可能不可得。
- 原严格 RGB-D 解码器要求完整配对；缺关节等情况只保留其他有效组件，不单独
  解出未经该验证的深度。内外参、时钟同步、TCP 绝对精度均无新增核验声明。
- 审计钩子是固定工具 Server 的纵深保护，不是任意恶意 Python 的 OS 沙盒，
  也不能代替父进程 Codex 的终端权限控制。

## 下一步

本阶段到此停止。应先恢复现有只读 Bridge/SSH，由本脚本重新验收 A–F 和两次
时间戳推进，另行安排运行中断线/恢复验证。之后再单独确认 Skill Graph 或 Codex
Profile 集成范围；本轮未开始这些工作，也未请求任何真机运动。
