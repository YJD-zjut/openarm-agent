# 最新更新：启动已恢复

用户已批准参数响应/状态反馈分类修复，原阈值不变。新驱动97029已通过原14s启动与10s独立保持，日志logs/measured_gripper_startup_20261202_162439；旧85735/95485及其计划全部失效。Retained JTC已加载inactive，forward/gripper/JSB保持active。Bridge已刷新，health关节新鲜。没有任务运动/开爪。独立Agent的网关403仍需复查，不宣称模型链已恢复。

以下保留此前失败交接历史，以上为最新状态。

# 独立运行与账号切换接管 · 2026-12-02

## 接管

在同一个Ubuntu用户yjd下（ChatGPT账号可切换），打开终端：

```bash
~/.local/bin/openarm-session attach -t openarm-agent
```

这是独立tmux中的 `codex --profile openarm`，不是第二套Harness。Ctrl+b再d只分离终端，不退出Agent。请勿在实验执行途中输入exit/Ctrl+d或停止服务。当前默认MCP仍disarmed，不会因为接管而自动运动。

```bash
systemctl --user status openarm-driver openarm-bridge openarm-observer openarm-moveit openarm-agent
```

每个进程位于独立openarm-*.service cgroup，与原Codex终端scope分离；用户级服务未设置开机启动，Restart=no，不会在故障后自动重启硬件/执行动作。关闭Codex会话或终端与注销Ubuntu/关机不是一回事；未启用linger，后两者不能保证继续运行。

服务单元：~/.config/systemd/user/openarm-*.service。
脚本：integrations/codex_openarm_mcp/runtime/services/。
日志：logs/persistent_runtime_20261202/。
本地tmux仅解包Ubuntu软件包到~/.local/share/openarm-runtime/tmux，不修改系统依赖。openarm-session包装器设置其本地动态库路径。

## 当前真实状态（后续必须重查）

用户重新上电后批准重启。旧driver85735、Bridge85937等已停止。停止后原状态查询双侧8/8 state0。
新driver95485（服务主进程95450）已加载同封存measured-v2硬件和Retained JTC插件搜索路径，但原启动检查在激活前失败：activation_requested=false，Gripper moved before enabling。右hardware inactive、左unconfigured；不能称已启用保持。没有本轮轨迹、开爪或闭爪。

原日志logs/measured_gripper_startup_20261202_161901/activation.txt、logs/stage3_recovery_hold_20261202_161901/can.jsonl。诊断发现id24的0800550a01000000疑似查询回显被解码为-12.4676rad，其他反馈约-.04711..-.04673rad；仅线索，未修改核心报文解析/门限，未自动重试。

旧Cartesian JSON仍可能85735，当前无通过完整启动的新参考；绝不可执行旧observation_pose_1796198998709076182计划，该计划绑定旧驱动。

## 已完成的软件工作

- 用户明确批准取消分析链的30秒硬拒绝。Snapshot超过原30秒仅标age/aged，原时间戳/revision不变，缓存数量和内存限制不变。可读旧深度、提案和诊断，但全部requires_execution_revalidation。
- 原执行器新鲜反馈/实际起点/连续参考/碰撞保护未改；动作完成前旧图不得冒充完成后新图。
- get_available_skills可同次proposal原校验，减少模型往返。257测试PASS；后续阶段/原子校验60项PASS。
- 新观察位路径从旧驱动85735曾重规划成功49points/4.7906s/293配置检查；不是执行成功，换驱动后全部作废。
- 原disarmed MCP验证bundle曾因环境加载顺序ModuleNotFoundError失败；runner已改成先加载哈希ROS环境再核验FK目标，实际disarmed复验通过。后续修复仍需回归测试。

## 正确任务顺序

global D415目标判断 -> 原图谱move_to_observation_pose -> 从当前状态重新规划并经MCP原保护执行器到位 -> 新D435局部目标判断 -> prepare_grasp -> 接近/闭爪/抬升。

不能从下垂D415图直接跳抓取。观察位参数e08_right_observation是真机Adapter显式绑定成功基线initial_observation的编码器FK GOAL，不是复用旧轨迹。原基线、控制器、ACM、安全门限不改。

本轮只完成持久服务并保留失败证据；先处理当前启动的报文分类线索，核心检查修改仍需说明并获得批准。不要盲目重试/使能/复位或把旧引用重绑定新驱动。
