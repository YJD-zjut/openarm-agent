# OpenArm VLM Agent

基于中文任务、模拟场景和技能前置条件的操作规划原型。桌面端负责非实时决策，实验室笔记本保留 OpenArm 运动控制与安全链。

## 环境与运行

在项目根目录执行。当前使用 Ollama 0.40.17、Qwen3-VL 8B Q4_K_M 和 Python 3.13 虚拟环境。Agent 仅依赖标准库，支持 Python 3.10 及以上。

创建虚拟环境

```bash
~/anaconda3/bin/python -m venv .venv
```

Ollama 已在项目的 `.runtime/ollama` 下解包，模型位于 `.runtime/models`。本地推理进程停止后，可在单独终端启动。

```bash
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_MODELS="$PWD/.runtime/models" \
  .runtime/ollama/bin/ollama serve
```

```bash
.venv/bin/python scripts/verify_vlm.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m openarm_agent.agent '把红色方块放进蓝色盒子。' --fail-grasp-once
```

实验结果写入 `logs/`。VLM 检查包含模型版本、GPU 驻留、图像、中文任务、目标 Schema、推理时延和显存采样。Agent 日志依照调用顺序保存场景、技能可用性、模型决策、调用、恢复与最终状态。推理时延单位是毫秒，任务总时长单位是秒。

## 项目结构

- `agent` 组织任务状态、模型决策与实验日志。
- `vlm` 调用本地 Ollama，`schemas` 校验目标及技能输出。
- `perception` 定义模拟场景，`skill_graph` 根据状态计算可执行技能。
- `skills` 注册并执行模拟动作，`evaluator` 独立检查目标关系。
- `recovery` 将失败与尝试预算反馈给 Agent。单次任务最多 14 步，累计失败 3 次即停止。
- `bridge` 定义真机通信的类型契约。本地模拟网关实现该契约。添加 `--lose-reply-once` 可模拟技能已执行但回包丢失，Agent 按原请求 ID 查询。

当前端到端场景支持已知方块放入已知盒子。对齐、磁吸装配和真机接入见 [对接计划](docs/OPENARM_BRIDGE.md)。

## 真实观测只读演练

按 [跨网络配置](docs/REMOTE_NETWORK_SETUP.md) 建立 SSH 隧道，将台式机
`127.0.0.1:18765` 转发到笔记本 `127.0.0.1:18765`，并保持本地 Ollama 运行。

```bash
.venv/bin/python -m openarm_agent.agent --real-observation '判断能否抓取画面中的红色方块。'
```

该入口仅支持红色方块抓取可行性演练。D435 图像和七轴反馈进入同一次 VLM 请求。
当前几何输入不足以确认可抓取，Skill Graph 只允许补充观测。
请求在本地模拟执行器校验和执行，笔记本只接收 GET /observation。
`logs/` 保存一次完整的 JSON 轨迹和对应 JPEG。
