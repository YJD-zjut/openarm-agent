# OpenArm RUA V3.1 离线开发版

OpenArm Robot-Use Agent。模型自行选择观测、计算、行动、复核与停止。当前为真机站开发分支，已验证静态采集和隔离规划，尚未验收 V3 真机运动。

生产入口为 Codex 原生会话和 `integrations/codex_openarm_mcp`。ROS 2 Humble 下的独立服务负责状态、规划和执行。双臂模型当前仅开放右臂受保护工具。旧 `src/main.py` 用于早期演示。

- [V3.1 通用抓取几何、批量感知与回执验证](docs/RUA_V31.md)
- [架构与接口](docs/RUA_V3.md)
- [迁移和归档索引](archive/README.md)
- [开发与操作边界](AGENTS.md)
- 实验仓库 `RUA-experiments` 的 `research/rua-v3-offline` 分支，见 `research/rua_v3/REPORT.md`。数据与模型不随本仓库分发。

## 本机离线检查

在已部署的学校电脑上执行。普通 Git 检出缺少封存基线、模型、驱动部署及现场配置。以下命令不启动机器人。

```bash
cd /home/yjd/openarm_rua/integrations/codex_openarm_mcp
source /opt/ros/humble/setup.bash
.venv/bin/python -I offline/check_deployment.py
bash offline/test_rua.sh
.venv/bin/python -I offline/profile_smoke.py --text
```

只读场景服务可单独使用 `.venv/bin/python -I -m openarm_mcp.server --bridge --scene`，通过 MCP stdio 连接。实际读取需要已运行的只读 RobotBridge。独立感知模式没有执行工具。实验启动器 `bin/openarm-experiment` 会启用受保护执行，仅用于已确认范围的现场实验。
