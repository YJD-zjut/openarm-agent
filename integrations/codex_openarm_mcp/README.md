# 观察位流程修复（2026-12-02）

原观察位技能参数、受保护执行入口和真实回执阶段投影已接通；254项测试通过，真实Codex提出观察位技能且提案校验接受。未执行真机观察位运动，不代表完整抓取已通过。详见[审查与验收](acceptance/observation_workflow_repair_20261202/REPORT.md)。

# Stage4首次Codex MCP真机单段完成

execute_skill复用原图谱/保护执行链，实际approach成功，关节FK到位误差0.856mm/0.405°，无夹爪动作；Codex已读取新双相机反馈。不是抓取/抬升成功。
[真实执行报告](acceptance/stage4/REPORT.md)。右臂当前保持新预抓取参考，不是下垂；默认Profile仍disarmed。

# 开爪后隔离规划对照完成

单次授权开爪已完成；保存的实际开爪后状态中，一个候选通过47/12/13路点三段规划。不是实时Codex全链通过或真机抓取成功。当前驱动/Bridge在继续检查时已不存在，未自动重启。
[完整报告](acceptance/stage3_6_open_replan/REPORT.md)。

# Stage 3.6 有限IK诊断完成

本轮72个既有候选：61个夹持IK未找到解，11个解出但碰撞（含2个机器人—桌面碰撞），无全部端点有效候选，未进入完整路径规划；零真机动作。
详见 [本轮报告](acceptance/stage3_6_finite_ik/REPORT.md)。183项回归与2项ROS消息Mock测试通过。

# Stage 3.6 接线更新

实际夹爪/FK Snapshot关联、标定来源、任务视觉判断绑定及实时双候选诊断已接入。
183项回归通过；完整实时自主三段规划尚未通过，不能执行抓取。
详见 [接口说明](STAGE3_6_WIRING.md) 和 [实际验收报告](acceptance/stage3_6_wiring/REPORT.md)。

# Stage 3.5 更新

新增纯几何预览与隔离 MoveIt 检查，见 [STAGE3_5.md](STAGE3_5.md) 和
[实际验收报告](acceptance/stage3_5/REPORT.md)。完整抓取/实时状态未通过，不是运动授权。

# Stage 3.4 更新

新增只读 Skill Graph 查询、提案验证和固定历史回放，详见 [STAGE3_4.md](STAGE3_4.md)。
实际结果与未通过项见 [Stage3.4 验收报告](acceptance/stage3_4/REPORT.md)。
以下原有 Stage3.2/3.1 文档保留作历史说明。

# OpenArm Codex MCP Adapter — 3.2

当前 Stage 3.2 已实现固定 GET RobotBridge reader、五个观测工具和 Snapshot 缓存。
默认仍为 3.1 自检模式，显式 `--bridge` 才启用观测。原右臂启动及真实双相机
RGB-D/内参/关节、断连恢复验收已通过，最新结果见 [LIVE_20261201.md](LIVE_20261201.md)。
完整接口、启动方式和真实性限制见 [STAGE3_2.md](STAGE3_2.md)，
验收结果见 [STAGE3_2_ACCEPTANCE.md](STAGE3_2_ACCEPTANCE.md)。

以下保留为 Stage 3.1 的历史说明；其中“未接入/仅两工具”描述的是默认自检模式。
当前依赖锁已更新；原 3.1 版本保留在 `acceptance/stage3_1/requirements-py312.lock`。

独立的官方 Python MCP SDK stdio Server。本阶段仅支持 Adapter 自检，未连接
RobotBridge、ROS、相机、CAN、Skill Graph 或 GPT。状态 `ready` 仅表示 Adapter
自身可用；响应明确包含 `robot_connected=false`，不能作为真机在线证据。

## 环境与安装

- 检查到系统 Python 3.10.12，常见路径未发现 Python 3.11。
- 使用已有 `/home/yjd/miniforge3/envs/lerobot-py312/bin/python`（3.12.13）
  创建本目录 `.venv`，未更改该源环境、系统 Python 或 ROS2 依赖。
- 官方 PyPI 发布 `mcp==2.3.0` 声明 `Requires-Python >=3.10`。
  本次只在 3.12.13 实际验收，不声称已在 3.10/3.11 验收。
- 直接依赖：`mcp==2.3.0`、`anyio>=4.9,<5`；Python 3.10 条件依赖
  `tomli>=2,<3`；测试依赖 `pytest>=8,<10`。
- `requirements-py312.lock` 记录本次已安装的依赖版本，不包含凭据、环境变量
  或开发者本地 editable 路径。它是本次 3.12 环境快照，不是跨平台锁文件。

在本目录运行：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python -m venv .venv
.venv/bin/python -I -m pip install -r requirements-py312.lock
.venv/bin/python -I -m pip install --no-deps -e .
.venv/bin/python -I -m openarm_mcp.server
```

推荐始终使用 `-I`，避免继承当前 ROS shell 的 `PYTHONPATH`、用户 site-packages
及 Python 环境注入。stdio Server 等待客户端发送协议，不主动发送机器人数据。
配置文件可选：`--config /绝对路径/config.example.toml`。

## 唯一工具

| 工具 | 参数 | 数据来源 |
|---|---|---|
| `get_adapter_status` | 无 | Adapter 固定状态与版本 |
| `get_adapter_capabilities` | 无 | 固定工具白名单与拒绝能力 |

工具 schema 为不允许额外字段的空对象。省略参数、`null` 或 `{}` 均表示无参数。
没有任何机器人读取/执行工具，没有动态注册接口、MCP resources 或远程传输。

## 强制边界

1. `dispatch_tool` 仅允许两个固定名称。未知工具、运动/夹爪请求、任意代码、
   shell、URL 等参数均返回错误，不能通过参数选取后端或执行函数。
2. 配置只接受 `[adapter]` 下的 `transport="stdio"`、`read_only=true` 和日志级别。
   其他顶层或子字段全部拒绝；不能配置后端地址、凭据、工具或控制权限。
3. 生产入口在运行 stdio 前安装进程审计钩子，拒绝网络套接字、连接、监听、DNS、
   子进程及 ROS/现有动作模块导入。事件循环所需的 AF_UNIX 套接字创建保留，
   连接/绑定仍被拒绝。SDK 导入的传输依赖不等于已启用 HTTP 服务。
4. 不导入或实例化原 Agent、RobotBridge.submit、SkillExecutor、控制器或 ROS。
   静态导入白名单和独立子进程测试防止误接动作链。
5. stdout 专用于 MCP：SDK 持有协议描述符；Python stdout 在服务期间另行指向
   stderr，避免缓冲的 `print` 在退出时污染协议。日志也只走 stderr。
6. 不读取凭据或环境密钥，不输出参数值/异常详情/traceback。SDK 工具参数校验
   隐藏输入值；异常返回稳定错误码，后续协议请求仍可继续。

审计钩子是本进程固定工具表的纵深保护，不是运行任意恶意 Python 的 OS 沙盒。
Adapter 不提供这种代码执行能力，也不约束父进程 Codex 自身的终端权限。
修改本项目源码或依赖属于受信任开发操作，不能由 MCP 工具完成。

## 本地测试

先安装本项目（测试子进程使用 `-I`，不依赖 `PYTHONPATH`）：

```bash
.venv/bin/python -I -m pytest -q
```

测试包括配置拒绝、固定工具表、禁止动作模块、禁止进程/网络/CAN 创建、官方
SDK 客户端连接、两工具往返、三次独立启停、非法参数、一次模拟工具异常、
异常后的正常请求、stdout 协议纯净和诊断信息脱敏。所有子进程有测试超时。

测试中的客户端/Server/stdio 管道是真实本地进程；故障注入工具是 Mock。
没有 Mock 机器人结果，更没有真实机器人链路验收。详见 `ACCEPTANCE.md`。

当前 Codex 执行沙盒内观察到 AnyIO 线程读取不完成，最小独立示例同样复现；
同一测试在获准的沙盒外执行通过。不要以增加循环、放宽 Adapter 审计钩子等
方式掩盖该环境限制，也不要将测试中的执行许可写入 Codex Profile。

## 后续 Codex 配置示例（未应用）

以下内容仅供单独批准的 Profile 集成使用，不能写入默认 Plus 配置：

```toml
# 后续添加到 ~/.codex/openarm.config.toml；保留原内容和 node_repl。
[mcp_servers.openarm_readonly]
command = "/home/yjd/openarm_skill_graph_demo/integrations/codex_openarm_mcp/.venv/bin/python"
args = ["-I", "-m", "openarm_mcp.server"]
enabled_tools = ["get_adapter_status", "get_adapter_capabilities"]
```

不包含 API Key、凭据脚本调用或任何沙盒/审批覆盖。3.1 未改动上述 Profile。

## 后续 3.2

待批准后独立实现固定 GET 白名单的 RobotBridge reader，先用封存数据验证格式、
时间戳与断连错误，再单独验收真实只读链路。保持部分缺失和历史证据标记，
不补造 TCP、同步状态或夹爪数据。不在本阶段提前实现 reader 或机器人工具。


双相机auto选择、程序准备和最终接近/闭爪/抬升接线见 [CONTINUATION_DUAL_CAMERA.md](CONTINUATION_DUAL_CAMERA.md)。新分支尚未完成真机动作验收，默认保持disarmed。

方块夹持面对齐修正、源版本与离线量化结果见 [FACE_ALIGNMENT_FIX.md](FACE_ALIGNMENT_FIX.md)。新姿态必须重新规划，不能重用旧yaw标签或运动包。
