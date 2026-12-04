# OpenArm 笛卡尔位置外环：第一阶段适配

本次只完成代码、编译、离线检查与隔离ROS模拟。没有启动机械臂、发送CAN帧、更改底层参数或执行新的真机轨迹。模拟结果只能验证数据流，不能证明20mm欠行程已修复。

## 来源与接入层

原始压缩包的完整两套源码/README保存在 `external/openarm_export_final/`，SHA见 `PROVENANCE.txt`。重点移植定点版本，连续轨迹版仅作参考。后者采用非累积的瞬时雅可比修正，并向MIT发送dq参考，与本次位置外环不同，没有混入本实现。

数据流：`joint_states(按名称提取七关节)` → 实际q的FK/雅可比 → 位置外环 → `/{side}_forward_position_controller/commands` → 原有ROS2 hardware → 原有MIT发送。新C++程序没有CAN依赖、没有effort/velocity发布器，不启停硬件、不切换控制器。JTC不得同时驱动同一组position接口，其他位置发布器必须退出。

复用项目URDF的 `openarm_body_link0 -> openarm_{side}_hand_tcp`；未复制同学未知的training_axes变换、HOME、关节限位、MIT增益和负载参数。使用KDL解析雅可比取平移三行，数值检查与FK有限差分一致。只控制XYZ，记录相对参考姿态角，不控制姿态。离线定点规划器实现同学的400步位置IK、lambda=.05、单步±.05rad和1e-5m收敛条件；固定A直接复用历史IK关节参考，避免引入不同轨迹。

## 外环

每20ms：

```
p_ref = FK(q_ff(t)).translation
p_actual = FK(q_actual).translation
e = p_ref - p_actual
J = translation_jacobian(q_actual)
delta = J.T * solve(J*J.T + lambda^2*I, e)
if norm(e) > deadband:
    corr += clip(delta, +/- correction_rate_rad_s*dt)
    corr = clip(corr, +/- max_correction_rad)
dq_filtered = (1-alpha)*dq_filtered + alpha*dq_actual
q_cmd = joint_limit_clip(q_ff + corr - damping*dq_filtered)
```

默认值保留同学有效组合：死区1mm；修正速率0.02rad/s，等价其50Hz下每周期0.0004rad；每关节累计上限0.08rad；速度阻尼0.06s；50Hz滤波alpha=.3；DLS lambda=.02。真实周期用于速率/滤波换算，超过原60ms调度门槛即停止发布，不补发追赶。

误差针对**当前轨迹参考**计算，避免原程序在斜坡开始时即用最终目标积分。分段间不清零corr，以免命令突变；使用当前误差后，返回期间能逐步反向修正，但仍可能有历史依赖，必须看日志。输出复用既有 `position_code_math.py` 的码中心约定，防止解码角再编码时偏一格；C++做等价实现并穷举65536码验证，不改底层MIT编码。日志同时记录数学q_cmd与实际发布的q_published。新一轮独立试验从corr=0开始，不能把两次实验的隐藏累积量混用。终点保持期间继续闭环；达到死区只冻结累计量，仍保留速度阻尼。关节限位饱和时回算累计量，避免不可执行方向继续积累。不新增重力/摩擦/关节积分补偿。

`mode=open` 原样发送q_ff，不叠加外环修正与速度阻尼；`mode=closed` 启用以上算法。同学源码实际上在open模式也叠加阻尼，与其README的“IK only”表述不同；这里明确采用纯前馈作为对照，不隐藏该区别。两模式共享同一CSV、初态要求及底层参数，外环配置不在运行中切换，避免突跳。

## 当前项目底层核对

本轮只读进程检查未发现运行中的 `ros2_control_node` / `gravity_match_node`，因此不把历史PID当成当前运行证据；未重启硬件；进程不存在也不表示电机已失能。以下为项目最后实际部署记录，不是今天实时电机读数：

- 左臂hardware：`generated/stage3_left_comparison_20261111`，`openarm_hardware/OpenArm_v10HW`（插件XML已核对），源 `src/openarm_hardware/src/v10_simple_hardware.cpp`。last loaded库SHA256 `aa1252905296e127e387c15bafb19ce4ac94ffe777c127075b823846c74f6aad`，具体依据见既有在线部署记录。
- 七关节名义Kp `[66,66,60.5,58.08,13.2,20,13.2]`，Kd `[2.8,2.6,2,1.8,.8,.7,.6]`。实际编码有量化，原始CAN保留代码值，不能用名义值替代测量。
- PMAX均12.5；VMAX `[45,45,10,10,30,30,30]`；TMAX `[54,54,28,28,10,10,10]`。hardware100Hz，外环50Hz；position链路MIT目标速度名义0。本次不修改这些值。
- 当前stock模型手质量.422kg；不自行加入D435估算负载。URDF已有惯性张量问题见 `docs/MIT_MODEL_AND_COORDINATE_AUDIT_20261111.md`，本次不改模型。
- 重力复用 `gravity_feedforward.hpp`；左臂最后是native OFF + 独立 `gravity_match_node` 经effort接口发送，右臂最后采用native。原scale=.75、2s渐入、每周期.04Nm slew及关节上限保持不变。本模块 `gravity_source=existing` 仅声明外部负责，**不自动启用**；`none`同样不发力矩，也**不自动关闭**现有补偿。缺失同学gravity header/payload不影响本模块编译。

真机对照前必须重核加载库/控制器、实际wire增益、零速度参考、FF来源与scale；同组不得混用左右臂、FF开关、姿态或负载。不能为复现旧Y欠行程去擅自关闭现有FF。

## 编译与离线验证

在项目根目录：

```bash
source /opt/ros/humble/setup.bash
cmake -S ros2/cartesian_outer_loop -B /tmp/openarm_cartesian_outer_build -DCMAKE_BUILD_TYPE=Release
cmake --build /tmp/openarm_cartesian_outer_build -j2
ctest --test-dir /tmp/openarm_cartesian_outer_build --output-on-failure
```

C++17 / ROS2 Humble / 系统Eigen、Orocos KDL、urdf、kdl_parser。测试报告 `results/cartesian_outer_loop/offline_report.json`。最终模拟结果在 `results/cartesian_outer_loop/mock_release/`，由 `tests/cartesian_outer_loop/ros_mock_check.py` 在独立DDS domain219生成，不打开CAN。重跑命令：`python3 tests/cartesian_outer_loop/ros_mock_check.py results/cartesian_outer_loop/新的模拟目录`。脚本强制独立DDS domain219、本机通信，不打开CAN。输出目录不可覆盖。

`prepare_cartesian_outer_loop.py`已导出原固定A的4600点（0–91.98s，原92s离散定义）参考及SHA。此历史轨迹**尚未绑定当前姿态，不能直接执行**。如从新鲜保留参考设计局部单轴往返，可用 `prepare_cartesian_outer_point.py --side right --start-reference '[七个当前保留参考角]' --delta-mm 0 20 0 --ramp-seconds 8 --hold-seconds 12 --output 新文件.csv`。仅离线，输出IK、速度、加速度和摘要；还需按现有检查确认动态限值/姿态与当前实际状态。

仅计算、不发送命令：

```bash
/tmp/openarm_cartesian_outer_build/cartesian_outer_loop --ros-args --params-file ros2/cartesian_outer_loop/defaults.yaml -p mode:=closed -p log:=/tmp/unique_closed_dry.csv
```

dry-run需要反馈，但不会创建position发布器。关闭闭环用 `-p mode:=open`，启用用 `-p mode:=closed`。`execute`默认false。每次日志需新路径。

## 下一轮有限真机对照（未执行，需具体轨迹确认）

1. 优先右臂复查固定A代表性X/Y；若当前是左臂，不把历史右臂CSV用于左臂。先根据新鲜状态绑定既有安全观察位和保留参考，不重置参考来强行通过起点检查。准备同一20mm XY往返参考，各段8s/保持12s只是历史设计值，重新核对后再确认执行。
2. 一次开环、一次闭环，逐次检查而非自动连跑。保持参考SHA、初始实际q/保留q、接近历史、无负载、MIT/FF配置一致。初始actual差超过既有.003rad条件就不作为匹配对照，不自动补做“预热”。有效改善后才各追加两次验证重复性。
3. 原始CAN监测复用既有 `Watch/ReviewedSpeedMonitor`，新薄适配器 `cartesian_outer_passive_guard.py` 仅被动监听，支持right/can0、left/can1，保留全部原始帧/解码。它不能代替重启前的总线映射核查。运行例：`python3 scripts/cartesian_outer_passive_guard.py --side right --output logs/新的目录`。它不发CAN控制帧。
4. 具体运动获批后才在上述C++命令加 `-p execute:=true`，同时提供 `-p 'expected_initial_actual:=[七个新鲜实际角]' -p 'expected_retained_reference:=[七个新鲜wire参考角]'`。程序要求起点匹配、独占position话题、被动guard正常；不会自动进入起始姿态。raw guard必须先运行且完整反馈ready。不提供复制即可执行的历史角数组，避免把旧状态当今天状态。
5. 保留原25ms反馈间隔、100ms量化速度窗口upper .18rad/s、瞬时.35rad/s/持续.25rad/s达30ms、60ms调度、100ms反馈freshness及.06rad参考误差检查。不因补偿上限.08rad而放宽.06rad门槛；若触发，结束本次候选，结合数据再审，不自动重试。guard和node均不会disable电机；停止发布只保留控制器最后命令，**不是立即制动**。
6. 记录每次新鲜加载配置及原始CAN；外环CSV记录时间戳、ref/actual XYZ、误差、q_ff/q_cmd/q_actual、dq、累计corr/滤波/阻尼、姿态差和限幅状态。用 `python3 scripts/evaluate_cartesian_outer_loop.py open.csv closed.csv --output 新比较.json` 比较未平滑数据；同时核对CAN增益、vref和FF未变。

通过：同条件Y实际FK行程明显脱离约2mm欠行程，XYZ RMSE、保持误差、往返残差改善超过对照自然波动，且无新增振荡/显著姿态漂移/非预期Z/保持退化。17–23mm水平行程、Z偏移约2mm内、往返约2–3mm可作后续任务参考；不是官方精度或本次已达结果。定位误差按编码器FK评估，不能当独立真实TCP精度。无明显改善、持续限幅、方向异常、振荡、反馈异常或保持恶化即停止，不转回MIT扫参。

回退：终止有限外环试验后保留最后指令与状态，按既有支持流程交回原位置发布器；**不能直接把q_ff或旧起点重新发出**，因为闭环corr可能非零，直接清除会跳变。开环下一轮需要重新审查接近与起点。底层源码、增益、编码和FF没有被本实现更改，无需换hardware库。

最新真机状态（2026-11-12）：两次开环A均因监测提前停止，尚无完整A或闭环结果；第二次原始双时间戳已定位用户态接收延迟。guard已复用既有独立接收子进程，原门槛不变；离线和一次12秒被动监听通过。当前为部分X保留参考，旧A不可直接重放；下一次4秒恢复+原A方案v3待确认。详见docs/CARTESIAN_A_OPEN_RETRY_RESULT_20261112.md。

接续已有闭环状态：参数`initial_correction_rad`及`initial_filtered_velocity_rad_s`默认七个零；只在明确接续时从上一轮末状态恢复。启动检查恢复后的q_ff+corr-damping*filter必须与当前wire参考码一致；开环仍要求零外环状态。不得清零已有补偿后重发旧nominal参考。首次定点成功及新接续版本离线验证见docs/CARTESIAN_CLOSED_STATIC_RESULT_20261112.md。新Y方案仅待审核，尚未执行。
# Correction limiter (2026-11-13)

`correction_limiter: legacy_component` preserves the original independent
component clipping. `correction_limiter: uniform_headroom` enables one scalar
for the seven-dimensional DLS increment, constrained jointly by the existing
per-step rate limit and directional remaining cumulative headroom. An outward
component at its cumulative bound pauses the whole increment; inward motion is
allowed. No post-addition cumulative component clipping is used in this mode.
The existing physical joint-limit clamp remains a final hardware protection;
if it activates, proportionality of the final command is no longer guaranteed.

The reviewed candidate explicitly uses `correction_rate_rad_s: 0.01`; the
historical defaults file still contains 0.02 and must not be used alone as the
candidate configuration. Other parameters are unchanged. Switch the limiter
only when constructing a finite run and preserve the retained correction and
velocity-filter seeds; changing the algorithm does not authorize clearing them.
The offline replay executable reads files only:

```
limiter_replay generated/v10_bimanual_stock_gravity.urdf \
  logs/cartesian_X_closed_20261112_01.csv /tmp/limiter_replay.csv
```

Historical feedback replay verifies command arithmetic and constraints. It
does not predict new motor responses, endpoint accuracy, or dynamic Z motion.


### 六维位姿外环和验收顺序

`task_space: pose6d` 与 `mode: closed`、`correction_limiter: uniform_headroom` 配合使用。默认是 `task_space: xyz`。节点仍按关节名读取七轴反馈，通过现有 CAN 监视器核对启动参考后进入同一位置控制器。六维目标由名义关节 CSV 的 TCP FK 给出。固定姿态平移应使用 `scripts/prepare_fixed_pose_reference.py` 逐样本求解关节参考，取已验收观察姿态的旋转作为固定姿态。该工具只生成离线参考，不建立物理垂直方向标定。

位置误差为 base 坐标下的目标减实际。旋转使用 `Log(R_target R_actual^T)`，与 KDL 空间雅可比的角速度行同系。旋转误差及雅可比角速度行同时乘以 `rotation_length_m`（初始 0.08 m/rad），再用同一个阻尼最小二乘解得到七轴增量。位置或姿态越过各自死区即更新同一修正向量。建议首轮保留 2 mm 位置死区和 0.01 rad/s 修正速率，姿态死区初值 2°。同一比例同时受速度、累计修正空间和关节限位约束。状态衔接沿用首帧冻结与修正/滤波种子；现有运动冻结窗口照常工作。三轴旋转误差记录在 base 坐标，不是欧拉角分量。

1. 离线核对左右臂六维差分 Jacobian、旋转方向、加权误差下降、靠近奇异姿态的有限修正、共同限幅及首帧。先执行 XYZ 回归。逐个检查固定姿态 CSV 的姿态、位置、参考限位、速度及加速度。
2. 从已审核高位姿态固定参考接入六维模式，先做静态保持。记录 XYZ、旋转误差、七轴参考/反馈、补偿和 CAN 保护状态。确认静态无漂移、振荡或持续饱和后，按 X+、X−、Y+、Y−、Z+ 各 5 mm 分步往返，三轮。记录实际起点及补偿历史；同条件试验须匹配两者。无法匹配时单独报告。2–3 mm 静态位置、3–5° 静态姿态、约 3 mm 非目标方向偏移为暂用工程参考。
3. 固定相同的参考文件、时长、起点及修正/滤波种子，比较连续更新、冻结和经离线筛选的单项更新方式。记录全程三维及姿态峰值误差、非目标偏移、到位时间、回位残差、复测分布、七轴参考/实发/反馈差。共享时钟只在数据支持时作为独立对照。使用已有保护停止失败轮次。
4. 先验收分步六维重复性，再进行 5 Hz 目标接口试验；按响应延迟、动态误差及序列执行情况决定是否进行 10 Hz。记录基于编码器 FK；真实 TCP 和抓取效果由外部测量或后续 D435/实际操作验证。
