# 双相机RGB-D决策证据适配

本次复用11月30日成功基线的证据组织方式，不新增Agent、工具或运动规则。
新增 `decision_evidence.py`，由现有 `get_robot_snapshot` 默认返回。
需启用既有 `--bridge --grasp-preview`（当前OpenArm Profile已具备）；默认两相机均读取。

## 一次Snapshot包含

- 顶层 `decision_summary` 按相机并列列出全帧与红色可见区域的有效深度比例、深度分位数及标定/完整性限制，便于 Agent 直接比较两路数据；详细数组仍保留在 `camera_evidence`。
1. 当前D415、D435原始RGB ImageContent。
2. 两路原始深度Blob资源（原编码/样本保留），各自内参、depth_from_color、revision和原始时间戳。
3. 每相机独立计算的深度有效率、基线HSV最大红色区域可见范围和有效深度比例。
   红色分割不是稳定物体身份识别；不拟合完整方块也能提供诊断，稀疏/缺失不由另一相机填补。
4. 使用原depth_from_color校正公式的可见红色表面光学坐标分布，最多24个base/TCP样本；
   仅在该相机序列号匹配、配对FK可用时提供历史外参假设下的base/TCP变换。
   未去除离群值，分位数不是同一材质点的位移，也不是完整目标位姿。
5. 两张深度可视化PNG：无效灰色，每相机独立显式数值色标；不能跨相机按颜色推断移动。
6. 同Snapshot配对夹爪/FK及原基线算法的名义手指碰撞网格包络。far pad是模型预测，非图像观测。
7. 可用时附加：本轮早先双RGB、当时深度支撑目标surface/质量、当前TCP中的条件式目标边界/
   接触中心关系/沿TCP Y的名义容纳间隔、已完成执行反馈和后续程序拒绝记录。

返回 `decision_image_order` 标明每张图来源。通过functions.exec调用时逐个 `image(block)`
转发全部ImageContent，`text`只打印必要结构化证据；将Base64整体text不会让模型看到图像。

不做双相机点云融合，不把两台设备时间戳接近宣称严格同步，不填补深度空洞/隐藏背面。

## 时序证据

复用基线 `review_saved_grasp_attempt.py` 的条件式关系：
先前depth-supported目标几何→当前实际FK下TCP中心和边界，前提明确为“如果目标保持不动”。
新单帧完整方块拟合失败不等于目标消失/移动，是否继续采用旧几何交给Codex比较前后双视图。
也不自动宣布目标静止、几何准确、夹爪已接触或可执行。

当前已完成approach的runtime bundle通过 `bind_decision_reference.py` 绑定同轮真实日志：

```bash
.venv/bin/python -I experiments/bind_decision_reference.py \
  --bundle-id <program_bundle_id> --summary <existing_current_task_summary.json>
```

这是程序整理已存在实验记录，不是新任务数据库；模型工具不能提交路径或构造历史事实。
manifest记录证据文件SHA256，图像路径/哈希验证，必须对应仍在线且加载封存库的同driver、live source、完成执行、历史采集早于当前；
不能将replay、不同驱动、未来数据或失败执行当当前任务历史。
默认从原retained-state文件的execution source识别当前bundle，也可用受限reference_bundle_id显式选。
当前任务此前CLI没有归档旧raw depth数组，故只提供已记录的深度几何质量并明确raw_historical_depth_arrays_available=false，
不伪造旧深度。当前双路原始深度可读取/归档。
未来新技能包需在程序登记时同样绑定本任务证据，未登记时明确缺失，不猜测目录或跨任务自动取最近日志。

后续原走廊拒绝和有限替代候选失败也保留在证据中；不能由视觉乐观判断推翻碰撞规则。

## 缓存与权限

所有派生证据及参考图像在捕获时固化进同一Snapshot；重复读取不会刷新参考、夹爪或revision。
原缓存数量/总内存限制/30s TTL不变；新元数据及额外图像计入内存预算，bytes不做额外大型副本。
参考可用性不是新增执行门限，这个模块无执行入口，不调用GPTBackend、ROS、CAN或任意HTTP。
原控制器、图谱语义、校准、安全阈值/ACM/touch_links均未修改；新增数据均保留verified=false。

## 验证

212项回归通过：新增18项覆盖双路数值分析、稀疏深度、缺失源、校正深度公式、未知外参、
名义包络、条件式几何、跨driver/replay/未来/篡改引用拒绝、缓存不混帧/内存/过期及原深度不改。
真实只读MCP已读到6张图、2份原始深度资源、两相机独立有效分析和同轮参考。
真实Codex图像理解与双路数值引用见 acceptance/dual_rgbd_decision/REPORT.md；
Mock测试不当作真实机器人任务成功率。本轮零手臂/夹爪动作。
