# Stage 3.2 — 固定 GET 观测适配

最新真实链路已经通过，见 [LIVE_20261201.md](LIVE_20261201.md)。本页后文的
“未连接”描述保留最初环境记录；Adapter 本身仍不启动驱动或执行机器人动作。
当前同机部署不需要 SSH。RealSense 设备选择须使用 SDK 编号
035622061159（D415）、216322071123（D435），不要使用 USB 描述符编号。

## 范围与运行

只提供观测，不启动 Bridge、SSH、相机、ROS 节点或机器人驱动，不调用 GPT，
不接入 Skill Graph。默认只保留两个自检工具。项目独立 Python 3.12.13 环境：

```bash
# 项目目录中安装；不使用系统 pip。
.venv/bin/python -I -m pip install -r requirements-py312.lock
.venv/bin/python -I -m pip install --no-deps -e .
# 显式启用五个观测工具；不自动启动后端。
.venv/bin/python -I -m openarm_mcp.server --bridge
```

也可通过可选配置的 `[bridge] enabled=true` 启用；示例默认 false。
配置不接受地址、端口、命令、凭据、动态工具或执行权限。
使用 `-I` 避免继承 ROS `PYTHONPATH`。系统 Python、原 Agent 和 Codex 配置未改动。

依赖：MCP 2.3.0、AnyIO、Pillow；NumPy 只用于测试读取封存 `.npy`。
`requirements-py312.lock` 是本次 Python 3.12 依赖快照，不是跨平台锁文件。

## 文件与调用关系

`server.py` → 工作线程 → `observation_tools.py` → `bridge_reader.py` → 固定 GET。
JSON 响应交给 `observation_decode.py`，完整 RGB-D 调用原
`ObservationClient._snapshot()`，复用原 `RobotSnapshot`、深度限量解压和时间配对。
不使用原客户端的 HTTP `observe()`；原核心代码未修改。
有效组件存入 `snapshot_store.py`，MCP 图片和深度资源从同一缓存读取。

旧观测模块只从固定仓库目录加载，并校验解码器文件来源。允许的旧模块仅为
observation_client 及其 bridge/schemas/easg 证据类型依赖，不实例化 Agent 或执行器。
`SerialChainKinematics` 已复查，但本阶段不需要 TCP，因此没有导入或调用它。

## RobotBridge 接口映射

固定地址 `http://127.0.0.1:18765`，不使用 HTTP 代理、不公开监听、不自行建立 SSH。
跨机器仍由已有 SSH 本地转发指向实验主机的 loopback 18765。

| 用途 | D415 | D435 |
|---|---|---|
| 优先 RGB-D | `/observation/global_rgbd` | `/observation/local_rgbd` |
| 明确不可用时回退 RGB+关节 | `/observation/global` | `/observation` |
| 再回退 RGB-only | `/camera/global` | `/camera` |
| 健康检查 | `/health` | 同一接口 |

每相机只采用一份响应，不拼接回退前后的数据。连接失败、超时、无效 JSON、
重定向不会触发隐藏重试或历史数据回退。有限回退记录原路由错误。

连接超时默认 2 秒；socket 读取超时 3 秒；响应体循环另有 3 秒总预算；
响应上限 16 MiB。拒绝所有重定向、HTTP 压缩、非 JSON、超限/非法长度及截断响应。
每次连接在 finally 中关闭，没有持久连接池。

## 工具和参数

| 工具 | 参数 |
|---|---|
| `get_adapter_status` | 无；不主动查询设备 |
| `get_adapter_capabilities` | 无；只说明已启用能力及上次读取结果 |
| `get_camera_image` | `camera_name`，可选 `snapshot_id` |
| `get_camera_depth` | `camera_name`，可选 `snapshot_id` |
| `get_camera_intrinsics` | `camera_name`，可选 `snapshot_id` |
| `get_robot_state` | 可选 `camera_name`（默认 D435）、`snapshot_id` |
| `get_robot_snapshot` | 可选 `camera_names`（默认两相机）、`snapshot_id` |

相机名接受 D415/D435 或小写形式，拒绝其他字段。没有 snapshot_id 时获取新观测；
有 ID 时只复读该缓存，不请求网络或重写 revision。未捕获/已淘汰的 ID 明确报错。
`get_robot_state` 依赖所选相机端点，没有独立的关节 HTTP 接口。

## 数据结构与真实性

- 每个 frame 保留 `source`、`revision`、`revision_origin`、`verified=false`、
  `freshness`、`valid`、`status`、`components`、`errors` 和 `pairing`。
- RGB 使用 MCP `ImageContent`；文本元数据不含图片 Base64。完整解码验证 JPEG，
  输出真实尺寸、相机序列号、设备毫秒时间、时间域、主机接收 Unix ns。
- 深度使用 `ResourceLink`，URI 为
  `openarm://snapshots/<snapshot_id>/<camera>/depth-f32le`。
  `resources/read` 返回 `BlobResourceContents`：base64 只用于 MCP 二进制封装，
  不展开成 JSON 浮点数组。只允许已有缓存资源，不支持 URL 或文件转发。
- 深度保留原始小端 float32 米制样本、时间戳和 `depth_from_color`；明确标记
  `fully_corrected_color_camera_z=false`，不当成完整修正后的彩色相机 Z。
- 内参包含 width/height、fx/fy、ppx/ppy、畸变模型/系数。外参为 null，
  `extrinsics_verified=false`，不新增标定精度承诺。
- 关节只提供右臂七轴名称/弧度位置、存在的速度/effort、ROS 时间戳及存在的
  关节主机接收时间。没有时返回 null，不用图像时间补齐。
  TCP 未提供/未计算，左臂和夹爪没有观测。
- RGB-D revision 检查 Bridge 原值与相机、时间戳是否一致。RGB-only 没有 revision
  时明确标记为从该响应时间戳派生，不冒充 Bridge 下发值。
- Snapshot 顶层 `source=per_camera_sources`，各相机分别保留来源。
  `cross_camera_synchronized=false`；每个相机保持自己的 revision/时间戳，
  `image_content_order` 标记图像输出顺序。旧时间戳不会改成当前时间。
- `valid` 仅表示格式有效；`status=complete` 仅表示组件齐全，不是新鲜性、
  独立标定或运动授权。新读数据 freshness 仍为 unknown：没有独立证明两端时钟同步。
- `robot_bridge` 表示实际 HTTP 来源；测试明确使用 `mock_fixture` 或
  `historical_replay`，运行时没有历史文件回退。
- 缺失项返回 partial/failed 和具体错误。原严格解码器要求有效关节/内参/revision
  配对；缺少时不发布深度资源，但仍保留有效 RGB 等组件，不补造完整 Snapshot。

## 缓存与权限

默认最多 8 批、32 MiB（含估算元数据），年龄阈值 30 秒。达到数量/内存上限时
淘汰最早批次，单批超限报错。保留的过期元数据可读并标记 stale，但过期二进制
资源被拒绝。immutable JPEG/depth bytes 不重复复制，不写磁盘历史缓存。
这些是数据缓存策略，不是真机执行、接触或停止阈值。

原只读保护保持启用。默认禁止网络；仅 reader 的内部请求作用域允许
`127.0.0.1:18765` IPv4 TCP。其他地址/端口/DNS、CAN、子进程及动作模块仍拒绝。
没有 submit、技能执行、shell/Python、ROS Action/Service 或控制器工具。
审计钩子不是任意恶意 Python 的 OS 沙盒，也不控制父进程 Codex 终端权限。

stdout 专用于 MCP，日志/诊断走 stderr，不回显参数值、凭据或异常详情。
同步 HTTP 和 JPEG/深度解码通过 AnyIO worker 执行，最多 2 个并发 worker，
不直接放到协议事件循环。慢读取响应性和异常关闭已有自动化测试。

## 验收命令与限制

```bash
.venv/bin/python -I -m pytest -q --junitxml=acceptance/stage3_2/offline.junit.xml
# 仅需真实只读验收时显式运行；不启动或停止任何后端。
.venv/bin/python -I verify_live_readonly.py
```

Mock、真实本地 Mock HTTP/stdio、封存回放与真实 Bridge 结果分别记录，见验收报告。
当前 Bridge 没有监听，实际不可连接错误路径已验证；相机、RGB-D、关节及配对未验证。
没有人为断开正在运行的 Bridge，运行中断线只做了 Mock 测试。

当前执行沙盒内 AnyIO 最小线程读取也会阻塞；获准在沙盒外执行后同一测试通过。
未为此关闭 Adapter 审计或修改持久沙盒配置，具体底层 syscall 原因未测定。

## Codex 配置示例（未应用）

```toml
# 仅供后续单独批准后加入 OpenArm Profile；不写默认 Plus 配置。
[mcp_servers.openarm_readonly]
command = "/home/yjd/openarm_skill_graph_demo/integrations/codex_openarm_mcp/.venv/bin/python"
args = ["-I", "-m", "openarm_mcp.server", "--bridge"]
enabled_tools = ["get_adapter_status", "get_adapter_capabilities", "get_camera_image", "get_camera_depth", "get_camera_intrinsics", "get_robot_state", "get_robot_snapshot"]
```

无密钥或沙盒/审批覆盖；原 node_repl、Plus、OpenArm Profile 保持不变。
阶段结束后停止。先恢复已有 Bridge/隧道并完成真实只读验收，再单独批准后续范围。
