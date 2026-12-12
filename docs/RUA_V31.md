# OpenArm RUA V3.1 离线开发分支

基于 V3.0 的 eb22212080c115d14ff71a15798dfc564ec0903f。保持 V3.0 运行标识和原有武装开关。未进行真机运动或生产场景写入。需要恢复基线时，在无运行任务的独立工作树检出该提交，禁止重放旧动作包。

## 可按需调用的接口

MCP inspect_scene 和 Python SceneEngine.call 共用同一实现。以下调用独立可选，sid 为观测编号，mid 为具体一次测量的 measurement_id。

```python
engine.call("segment_many", snapshot_id=sid, camera="d415",
            descriptions=["pen", "small box", "white container"])
engine.call("grasp_geometry", measurement_id=mid)
engine.call("collision", measurement_id=mid, extend_to_support=True)
```

- 同帧 1 至 4 个英文查询共用一次隔离 CPU 模型加载。分组按请求顺序返回，实例可能重叠。每组最多物化 32 张掩码，instances 是面积达到 20 像素的连通域总数。截断有标记。分割失败不留下半批记录。worker_total_s 为整批开销，不能逐组相加。
- 观测身份包括 RGB 和深度内容摘要、标定、相机、快照和查询依据。禁止跨版本复用测量 ID。对象关联仍是 Agent 假设。相同像素的重复查询不会产生新物理证据。
- grasp_geometry 使用原始对齐深度和已有 mask_surface、contour_surface、grasp_candidates。拟合目标上表面，排除目标估计支撑面，检查邻域支撑点及角点高度。沿上表面法向推测高度，尺寸顺序为长、宽、高，单位米。6 mm 平面带、20 度法向一致性和邻域样本数仅用于筛查假设，不能用于控制验收。倾斜、堆叠、薄片、曲面及遮挡会造成偏差或拒绝。
- insufficient_evidence 返回阻塞原因。geometry_only 表示可构造外形假设但缺配对 TCP。preview 返回四个顶抓朝向，仅供几何研究。姿态使用 openarm_body_link0，夹指开口和接触中心未核验，未检查可达性、碰撞或物体随动。不生成执行凭据。
- collision 默认维持可见边界。extend_to_support 取可见边界和支撑面箱体假设的并集，拟合失败时显式报错。被深度滤波拒绝的掩码点仍参与窗口内剩余占据计算。场景只读，缺失空间、机器人自体、负载以及遮挡仍未解决。
- MCP 对外显示平坦参数，在调用处校验完整互斥规则。不可提交任意几何、位姿或应用场景指令。

## 真机兼容与反馈

新的 src/scene/target_box.py 接收明确的物体 ID、坐标系和三维尺寸。旧抓取准备与退回共用 commissioned_cube，保留 50 mm 基线和原有场景 ID。后续附着、支撑接触、释放和规划仍只验收过旧模型，禁止用字符串替换方式开放泛化执行。旧 ID 不得映射到任意分割结果。

动作回执必须匹配请求包。进程失败、矛盾成功、损坏回执或缺失结果不能证明未发生运动。已有结果文件拒绝复用。闭爪保留实际 outcome，空闭合不再提升为接触候选。控制参数、碰撞矩阵和重试策略未调整。

action_effect.analyze 独立计算名义动作与目标的一致性、规划起点与编码器起点差异、实际 FK 变化及末端残差。传入 intent 时须使用与请求一致的坐标系。外部观察 effect 可单独提供，缺失标签保持未知。评价器不参与调度或修正动作。

## 站点离线验证

在 integrations/codex_openarm_mcp 使用独立 shell，ROS 序列化测试需要 Humble 环境。

```bash
(source /opt/ros/humble/setup.bash && bash offline/test_rua.sh)
.venv/bin/python offline/profile_smoke.py --text
source offline/scene_env.sh
data="$HOME/RUA-v3-review/research/rua_v3"
out=$(mktemp -d)
.venv/bin/python offline/replay_targets.py "$data" > "$out/targets.jsonl"
.venv/bin/python offline/compare_segments.py "$data" > "$out/batch.json"
.venv/bin/python offline/replay_effects.py runtime/skills > "$out/actions.jsonl"
.venv/bin/python offline/target_shadow.py "$out/targets.jsonl" 0 > "$out/shadow.json"
```

回放需要现场模型、原始快照和历史动作目录。私域检查沿用 offline/private_scene.sh，限制 localhost 和独立域 73，先确认无现存服务。它仅验证历史场景模板与合成规划。测试明细在实验仓库 research/rua-v3.1-offline 分支的 research/rua_v31/REPORT.md。

独立保护场景维护新增 [check_protected_scene.py](../scripts/check_protected_scene.py)。该入口不依赖观察位、抓取任务或 Agent 阶段，也不改变控制器和允许碰撞规则。生产只读核查、显式恢复、异常协调和隔离回归见[运行手册 4.1](REAL_ROBOT_RUNBOOK.md)。

### MoveIt 终点精修
仅在几何解满足 0.1 mm、0.1° 且姿态超过 0.0011 rad 时，规划路径从该解以原关节边界和已有截止时间做最多 20 次 dogbox 函数求值。保留补偿余量，独立校验终点和后续轨迹。控制端和非 MoveIt 默认求解不变。

抓取预览保留原始候选，可选同帧支撑估计。按 pose_estimate_kind 区分，比较平移、旋转与顶面拟合误差。详见 [工具契约](TOOL_AND_EVIDENCE_CONTRACT.md)。

抓取候选可由 Agent 按几何与任务需求显式排序。预览和准备回执提供不同粒度的指尖桌面距离，见[工具契约](TOOL_AND_EVIDENCE_CONTRACT.md)。没有预设抓取角度或新增物理阈值。

末段历史样本摘要在 config/grasp_tracking_history.json，原始文件以 SHA256 关联。比较模式基于现有连续规划检查，未改变控制器、碰撞保护或到位阈值。详见[工具契约](TOOL_AND_EVIDENCE_CONTRACT.md)。

候选切换按同一观测与预览记录覆盖，提供备选比较和剩余搜索。Agent 自主决定是否继续，系统不会自动重发动作。详见[工具契约](TOOL_AND_EVIDENCE_CONTRACT.md)。
