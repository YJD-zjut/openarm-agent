# OpenArm 右腕 EASG 只读观测验证

2026-11-25，笔记本 Jolyne。范围是腕部三维动作空间可视化和距离观测。现有机械臂运动及夹爪接口未调用，ROS2 控制器、CAN、MIT 参数和现有运行中的 RobotBridge 未重启。

## 证据与结论

| 项目 | 已核查的证据 | 本轮结论 |
|---|---|---|
| 右臂关节反馈 | Bridge 订阅 `/joint_states`，按 `openarm_right_joint1` 至 `openarm_right_joint7` 提取位置，保留 ROS 消息时间和本机接收时间 | 接口和历史端到端数据存在。当前 `/health` 返回 `joint_state_fresh:false`。本轮缺少可配对的实时状态 |
| FK 与 TCP | `src/controllers/serial_chain_kinematics.py` 复用已审计的 URDF 串联 FK。模型基座 `openarm_body_link0`，TCP `openarm_right_hand_tcp`，由右手坐标沿 +Z 固定平移 67 mm | 软件 FK 可计算，夹爪物理 TCP 的绝对位置尚待现场核对。运行时显式选择已核对的 URDF |
| D435 彩色内参 | 实机 USB 查询序列号 `216322071123`。BGR8 640×480@30，fx/fy 607.539/606.184，cx/cy 325.525/243.888，Inverse Brown Conrady 五项系数全零 | 与 10 月同序列号采集元数据一致。现场 RGB 从现有 Bridge 实取，源时钟为 `global_time`，本样本接收晚约 32.8 ms |
| RGB-D | 实机枚举 Z16 640×480@30，深度尺度约 0.001 m/码，设备提供彩色和深度光学坐标之间的变换。新增模式使用同一常驻 pipeline 和 `rs.align(rs.stream.color)` | 本轮运行中的 Bridge 仍是原 RGB 配置，未验收新模式的实时配对流。历史俯视日志中红色抓取面 0/1600 点有有效深度，左侧背景 1578/2000 点有效，中位数约 220 mm |
| 腕部外参 | `config/calibration/right_wrist_216322071123_*` 同序列号历史候选记录的验证误差约 3.39–27.24 mm。通用旧 YAML 中另有序列号 `236422071100` 的标定 | 找不到适用于当前安装并有独立证据的外参。设备内部 RGB↔深度外参不能提供 TCP↔D435 光学外参 |
| 兼容性 | 原运行进程持续提供 D435、D415 图像。离线 HTTP 测试覆盖新处理器的四条旧观测路由和一条新路由 | 原接口字段兼容通过夹具测试。新进程硬件集成尚待切换时段验证 |

历史深度来源为 `logs/right_topdown_d435_target_20261123/depth_clearance_precheck/depth.json`。本轮实机内参、时钟、设备内部外参及状态快照见 `results/easg_wrist_grounding_20261125/live_readonly_audit.json`。

## 算法和接口

- `src/wrist_grounding.py` 将论文中动作坐标系绑定到右臂 TCP。经审查的 `T_tcp_camera` 表示彩色光学坐标到 TCP 的变换。取逆得到 `T_camera_tcp` 并投影原点及三条 30 mm 正轴。红 X、绿 Y、蓝 Z，光学坐标 X 向右、Y 向下、Z 朝前。翻转符号、TCP 原点或轴端点不可见、投影退化均有显式结果。FK 提供 `T_base_tcp`，固定安装的腕部相对投影由外参确定。
- 距离采用论文定义的 TCP 正 Z 接近射线。沿 0–400 mm 每 2 mm 投影，局部 3×3 邻域至少 7 个有效深度，深度跨度至多 10 mm。RealSense 对齐映射像素位置时保留原 Z16 样本，计算先通过设备内部外参恢复对应彩色光学轴的深度，再以首个前后交叉区间做插值。深度洞、遮挡起点、深度跳变或出视野均中止估计。圆点标出有效表面交点。这个距离对应可见表面，目标身份、接近路径和夹爪扫掠范围需另行验证。
- `scripts/run_readonly_robot_bridge.py` 新增 opt-in 配置及 `GET /observation/local_grounded`。接口返回带叠加的 `image`、七关节 `joint_state` 和 `grounding`。几何包含内参、相机和 TCP 坐标系、变换、时间差、轴像素、米制距离及 `usable_for_action`。诊断可返回 HTTP 200 和 `usable_for_action:false`。缺帧或禁用返回 HTTP 503。无有效距离返回 JSON `null`。
- 缓存帧上限 250 ms。配对选择最接近 RGB 源时刻的关节记录。RGB 与深度须同一时间域且相差不超过 20 ms。RGB 须能与主机时钟比较，关节源时间与 RGB 相差不超过 50 ms，关节本身年龄不超过 250 ms，模拟 ROS 时钟不作为实时关节证据。这些是首版拒绝阈值，后续用现场时序分布和实际误差核验。
- 原有 RGB 与 D415 观察路径仍可使用。现有运行中的 Bridge 已占用设备。切换时沿用原启动命令的参数，仅追加 `--local-grounding-urdf generated/v10_bimanual_stock_gravity.urdf`。确认旧进程释放摄像头后启动新版。HTTP 仍绑定 `127.0.0.1`，通过现有 SSH 隧道访问。

方法依据见 [EASG 论文 §3](https://arxiv.org/html/2610.12832v1)、[官方仿真仓库](https://github.com/General-Robo/EASG) 和 [librealsense 对齐实现](https://github.com/realsenseai/librealsense/blob/master/src/proc/align.cpp)。本轮适配正向接近射线，官方仿真实现还可分别显示正负两侧距离。

## 验证结果

```bash
source /opt/ros/humble/setup.bash
PYTHONPATH="$PWD/src:$PYTHONPATH" python3 -m unittest discover -s tests -p test_wrist_grounding.py
```

9 项通过。已覆盖正确的轴投影、100 mm 已知表面交点、深度光学坐标转换、错误安装标识、TCP 出视野、深度洞、起点遮挡、RGB-D 错时、关节过期、相机时钟域不兼容及五条 HTTP 路由的响应。实际 D435 RGB 叠加示例为 `results/easg_wrist_grounding_20261125/d435_actual_diagnostic.jpg`，显示 `GROUNDING UNAVAILABLE`，没有绘制几何箭头。正向投影和距离由 `synthetic_axes_100mm.png` 独立演示。

## 现场验证与启用条件

1. 保持本次安装不变，记录支架、夹爪 TCP 定义和安装标识。恢复已有的只读关节反馈并切换到新版 Bridge，连续采集 RGB-D 时间差、关节时间差和深度有效性。可在当前静止姿态将哑光平面与已知尺寸的 ChArUco 板放入相机视野。分别检查哑光板和红色抓取面的深度可用性。
2. 用与当前安装匹配的板与 TCP 相对几何进行静态外参核验。有独立测量的 TCP 固定夹具时，可在机械臂不动的条件下核对轴的投影和正 Z 物理方向。没有该夹具时，需要另行安排人工取得若干不同姿态的静止手眼样本和独立留出样本。对比板的角点重投影、板在基座坐标的稳定性，以及近工作距离的正 Z 交点与实测距离。单幅未知位置的桌面标定板不足以确定手眼外参。
3. 审查通过后制作 JSON 记录，并用 `--wrist-extrinsic-review <文件> --wrist-mount-id <当前安装标识>` 显式载入。记录字段为 `review_status: verified_current_mount`、`camera_serial`、`camera_frame: d435_color_optical_frame`、`tcp_frame`、`mount_id`、`urdf_sha256`、`approach_axis_tcp: +z`、4×4 `T_tcp_camera`、相对于 JSON 的 `validation_evidence` 路径及其 `validation_sha256`。程序检查来源标识、文件摘要和刚体矩阵；现场验证结论由实际测量确认。
4. 在真实腕部图像检查三个轴的方向、可见性和距离标注，记录与已知距离的差异。红色表面仍无有效深度时，保留不可用结果。这个阶段的验收范围是提交给 VLM 的只读观测。
