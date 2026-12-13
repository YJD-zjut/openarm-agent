# OpenArm V1 · RUA 本地 MuJoCo 后端

这是运行在独立 Python 环境中的实验后端。它不启动 ROS、不接 CAN、不导入生产执行器，也不向真实机器人发请求。请从本目录运行。它支持右臂基础操作和一个受范围限制的红色方块抓取技能。左臂为参与动力学和碰撞的被动任务背景。

## 安装与启动

已测试 Ubuntu 22.04、Python 3.10、MuJoCo 3.17.0、Humble 的 ament_index_python、EGL 离屏与 GLFW 桌面显示。安装需 Git、独立 Python、OpenGL 和 ROS 的包索引模块。仅构建 Xacro 使用 ament。不要启动真机工作空间。setup.sh 固定两个上游 Git SHA，默认在 .external/ 下载和生成，不使用系统 pip 安装。没有 ensurepip 时设置 PIP_PYTHON 为已有且支持 pip --python 的 Python 绝对路径。不要指向生产 ROS 工作区。已有安装可设置 OPENARM_SIM_ROOT 为包含 env、assets、legacy、stock.urdf 的绝对目录。

~~~bash
cd simulation
bash setup.sh
./sim tests
./sim viewer
./sim trial
./sim batch
~~~

viewer 是已知初始场景的确定性物理控制演示，关闭窗口退出。trial 从双相机观测计算，batch 跑六个独立确定性场景。要做模型实验，先确认本机 127.0.0.1:11439 正在运行支持视觉和原生工具的 qwen4 服务。程序只连接这个回环地址，未启动服务时直接报错，不会回退云端或硬件。./sim agent 使用默认抓取任务，也可在其后给一个带引号的普通任务。模型只获取任务、工具定义、实际工具回传与图像；程序不向模型提供源码、场景配置、仿真状态数组或评价输出。

每次运行打印 runs 下独立路径。对已有记录可执行以下命令，将 RUN_ID 换成对应目录名。

~~~bash
./sim evaluate runs/RUN_ID
./sim replay runs/RUN_ID
./sim replay runs/RUN_ID --export
~~~

回放加载 100 Hz 状态，不进行物理验证。保护层和独立评价器可读取物体真值及接触。它判断末段 100 个采样中是否持续同时接触两指、离桌且相对初始稳定帧升高大于 50 mm。无目标时需另看会话和运动次数，False 不等同任务失败。每次实验重建独立模型；物体只在初始化时设置自由体初态，无吸附、焊接、抓取后位姿覆写。仿真按动作推进，模型等待期间冻结，不能把推理耗时当保持时长。

## 接口与证据

|生产语义|仿真实现|差异|
|---|---|---|
|get_robot_state / get_robot_snapshot|backend.Sim，18 个关节反馈、右 TCP、双相机同一仿真时间，快照 ID|同步，无现实传感器时钟漂移|
|get_camera_image / depth / intrinsics|Sim.camera(name,snapshot_id) 及快照文件|本地数组和 NPY，不是 MCP 资源协议|
|inspect_scene|vision.detect 从可见红色像素和深度估计上表面|仅最大红色连通区、近似平行桌面；不支持任意物体或完整 Scene Engine|
|execute_robot_action|提取生产 robot_actions.schema 和 model_schema 两个纯函数，外层处理 after_operation；生产 action_effect.delta/residual|仅右臂，前乘 Base、后乘 TCP，均绕当前 TCP；局部采样 IK 路径和伺服，未调用生产守卫或补偿|
|运动可行性|check_motion，只读离散插值碰撞检查|不是连续路径证明，运动时另检查每步接触|
|prepare_grasp_preview / execute_grasp_attempt|有效快照衍生的单次候选，接近、腕相机复核、闭爪、抬升|同名语义子集，preview_id 本地协议，未复用真机执行包及异步事务|
|get_operation_status|按仿真操作编号回读|同步回执，非生产状态存储；不得接入生产服务器|

Sim.dispatch 处理动作；agent.invoke 是有限的白名单。未知工具不转发。新运动使旧预览和快照失效。空爪允许 open/close/release，闭合需 readiness 和空 blockers。带载释放的仿真限制见 TOOL_CONTRACT.md。闭爪完成不构成持物证据。

runs 下 config.json、operations.json、stages.json、candidates.json、快照、physics.npz、contacts.json、evaluation.json 分别保留初始设置、意图与实际反馈、阶段目标、候选拒绝、双图及深度、轨迹和独立世界效果。阶段插值为三次平滑曲线，ctrl 是控制参考，qpos 为实际状态。模型试验额外记录逐轮 JSON、原始返回、usage 与 history。不要把整个目录放进模型上下文。历史回放与评价器具有特权，普通工具无读取这些文件的接口。

## 模型与局限

来自 [OpenArm MuJoCo](https://github.com/enactic/openarm_mujoco) V1 源码，保留原网格、惯量、关节耦合、自碰撞排除和力矩上限。使用 [OpenArm Description](https://github.com/enactic/openarm_description) 旧版 V1 Xacro、仓库 stock 手部质量工具和生产文档的 67 mm TCP。官方 MJCF 95 mm、旧 Xacro 80 mm，生产 TCP 定义见 docs/MIT_MODEL_AND_COORDINATE_AUDIT_20261111.md。按 URDF 固定座、指根和关节轴设置模型，2/4/6 连杆原点沿自身轴移动时反向移动几何和惯量原点，保持刚体位置。stock.urdf 用于运动学，未把聚合的重力模型当成仿真分体惯量。掌部到 TCP 是名义变换，实际夹持中心尚未实测。

桌面和支架来自 config/scene/measured_20261130.json，D435 外壳为近似盒；D415 固定光学帧无独立外壳。外参来自 docs/v25_calibration/TRANSFORMS.json，未独立核实。OpenGL 到光学轴翻转 Y/Z。640×480 对齐 RGB 与 float32 米深度，3 m 外置零。无本地 intrinsics.json 时使用 fx=fy=610，主点 (320,240) 的近似内参。实测配置文件和原始轨迹应只保存在授权的私有位置。

Sim(cfg,planner) 可替换规划器。cfg 可设 seed、q0（18 维）、objects（桌面局部 u/v 米、yaw 弧度、red/blue/grey）、mass、mass_scale、damping、friction、gain、velocity_gain、torque_scale、gravcomp、latency_steps（阶段前静止步数）、depth_noise（米）。固定 50 mm 兼容方块，默认质量 55 g 和接触参数为仿真假设。默认理想重力补偿、增益调整，未辨识真实跟踪和死区。模型替换入口为 agent.trial 的 model 参数。尚无 cuRobo、学习、模型记忆或自适应补偿。

[MuJoCo Python](https://mujoco.readthedocs.io/en/stable/python.html) 方案可直接读写独立 MjData、精确步进、批量记录，适合替换 IK 和辨识参数。与 [Humble mujoco_ros2_control](https://control.ros.org/humble/doc/mujoco_ros2_control/doc/index.html) 相比，当前环境缺 MoveIt、controller_manager 和此插件，ROS 路线未实测。ROS 方案有利于控制器、规划及 MCP 复用，增加配置和异步状态成本。两者的动力学都取决于相同模型和控制条件，视觉均需单独标定。当前优先可复现离线试验，未声称性能超越 ROS。

## V0.2 专项实验

先阅读 EXPERIMENT_PROTOCOL.md、EVALUATION_PROTOCOL.md 和 TOOL_CONTRACT.md。以下命令均从 simulation 执行。study 默认执行完整矩阵，也可按参数只运行指定会话。summarize 将重新生成指定记录的 evaluation.json，历史原始归档应先解包到副本。

~~~bash
./sim dev
./sim study S08A S09D
./sim study > pilot.log
./sim summarize $(awk '/^S[0-9][0-9][A-F] /{print "runs/"$2}' pilot.log) > pilot.csv
~~~

study 使用独立同步上下文和本机服务。记录包含完整图像、推理和反馈，默认保存在忽略目录，不要上传到公开仓库。物理时间不含模型推理。相同调用参数计数包括合理复查，不能直接视为无效操作。场景字典还支持 edge 和 drop，分别为位置偏移及合成深度丢失。固定条带 mask 是传感器遮挡代理，不能代表场景物理遮挡。

## Simulation V0.3
Read EXPERIMENT_PROTOCOL.md, EVALUATION_PROTOCOL.md and TOOL_CONTRACT.md. Local only. Start Basalt separately. From simulation run `./sim probe03` for historical checks when authorized local runs are available, `./sim constraints03` for FK-derived constraint probes, `./sim research P4:S08:31:12 F2:S09:31:16` for development and `./sim formal03` for a fresh pilot. The lab data and historical IDs are private. Restore requires the original runs under runs/ and matching intrinsics, assets and Python dependencies. Do not feed docs into the model.

## Desktop 04
Use the same local environment as V0.3. From simulation run ./sim check04, ./sim fixtures04 (developer controls only), ./sim formal04 body0 judge0 aeg0 or ./sim formal04 for all registered blocks. Use ./sim score04 runs/UUID and ./sim replay runs/UUID. Results under runs/desktop04 hold slot indexes; individual natural runs and fixtures remain under runs/UUID. Never delete a slot to force a repeat. Interrupted entries are preserved. Use an independent workspace with the same local calibration for replication. See EXPERIMENT_PROTOCOL.md, EVALUATION_PROTOCOL.md and TOOL_CONTRACT.md.

### Spectator background

The viewer and replay (including exported frames) use a blue-grey sky and 20 cm checker tiles.
The ground mesh has both collision masks set to zero. The camera and trial code use
the plain model by default. Run `OPENARM_SIM_ROOT=$(realpath .external) .external/env/bin/python check_view.py`
to compare 500 steps with and without the background. Replay still uses recorded states.

### Simulation V0.5

See [PROTOCOL05.md](PROTOCOL05.md) for frozen readings, low-cost baselines and paired transfer. Use ./sim formal05 for a fresh acquisition. The optional ./sim probe05 and ./sim check05 require the V0.4 private runs tree. Prior reports and private evaluation data are never included in model requests.
