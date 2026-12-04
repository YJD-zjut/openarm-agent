# OpenArm 控制实现离线溯源与最小对照计划

后续新增参照：厂家新提供的 `/home/yjd/ros2_ws(1).zip` 已单独离线审计，见 `docs/NEW_VENDOR_SOURCE_REVIEW_20261022.md`。新包硬件J1 Kp为50，旧参照为20；J4增益不变，并补齐录制/播放和Python底层模块。以下历史报告保留原版本身份，不把旧包结论无条件套用到新包；新包尚未编译部署。

日期：2026-10-22。范围：本地文件、Git 元数据、构建记录和 `/proc` 只读检查；没有 ROS 查询、CAN 访问、真机指令、插件切换、参数部署或网络拉取。

## 结论

1. 当前加载的硬件接口确实不是交付 ZIP 中的原始实现，包含后来增加的重力前馈、位置积分、反馈轮询及诊断逻辑，MIT 增益也不同。
2. JTC 动态库来自系统 ROS Humble，不是本项目重新实现的 JTC；硬件插件、SDK、配置和上层执行包装发生了变化，不能混为一个“自研控制器”。
3. 已从历史 ZIP 在独立目录恢复并成功编译 SDK 和硬件接口，未启动。现有工作空间及标定、视觉、Skill Graph、ACT 文件未覆盖。
4. 历史交付版本、本机官方 Git 版本和厂家现在演示的版本不能视为相同。尚未获得厂家当前版本的提交号、固件匹配表和启动条件。
5. 现有差异足以支持受控对照调查，但不足以证明某项新增补偿就是迟滞、J4 不对称或反向运动的根因。

## 证据与版本身份

审计目录：`logs/control_provenance_20261022_01/`。包含 manifest、源码副本、逐文件 diff、运行映射、白名单环境变量、启动参数副本、当前库与静态 SDK 副本、隔离构建日志。

| 版本 | 位置与身份 | 限制 |
| --- | --- | --- |
| 历史交付候选 | `/home/yjd/文档/xwechat_files/wxid_j44k8pqwfkd122_3954/msg/file/2026-03/ros2_ws_new.zip` | 用户提供的交付参考，不等于厂家当前演示代码 |
| 历史展开工作空间 | `/home/yjd/ros2_ws`，硬件 cpp 与 ZIP 相同 | 根 Git HEAD `bb0a166c16bec148b464d3aef00e248f7686429e`，来源指向 Gitee；不能仅凭文件日期认定作者 |
| 官方本地快照 | `/home/yjd/openarm_repos/openarm_ros2`，origin `https://github.com/enactic/openarm_ros2.git` | 干净工作树，HEAD `3dd52700b343a6ea88407322a1203bf8e8515111`；未联网验证最新状态 |
| 另一官方快照 | `/home/yjd/robot_ws/openarm_ros2` | 同一 HEAD，核心 cpp 相同 |
| 当前开发源码 | `/home/yjd/openarm_ws/src/openarm_ros2` | 非 Git 工作树；不能逐行可靠归因给某个人或某次会话 |

ZIP SHA256：`a9aaf5799214b66bd29d875035d30a9f780590462fbdd0900f08c53693654bf0`。回收站同名 ZIP 相同。`/home/yjd/ros2_ws.zip` 整包 SHA256 为 `8de3e70077e10257c4a6cf0f70dbf82e6974db422e4f627c50277877a8fc9223`，核心历史硬件源码相同，不代表所有文件相同。

核心 `v10_simple_hardware.cpp` SHA256：

- 历史：`ba6545ad416e0c3135dafb1bfc2c4cd897cf04c9da244703e38d6dcb90d0a256`
- 官方本地快照：`611baeb7dc3f3572b4b1dc6b5b204bbe0dd35df400eefcb6b2c00c882e49179a`
- 当前：`ca75fa0dfd744787134147633d7b436cb82fa6c77f5e84c36ec35810b26ce724`

还发现 April 30 code-only tar、五月聊天附件中的工作空间副本及项目 `logs/*/original/` 修改前备份。后者是“某次补丁之前”，不能称作厂家原始代码。它们仍保留原位，本次未声称完成全部中间版本逐提交归因。

历史启动脚本包含 `/home/openarm/ros2_ws/install` 和另一工作空间路径，是工控机环境的线索，而不是完整磁盘镜像。未发现足以恢复完整原始系统环境的证据。脚本可能含凭据，不转载。历史 `init_motors.sh` 涉及 FLASH 波特率写入及零位设置，即使跳过零位也不可当作只读检查执行。

## 当前实际加载链路

### 主目录工作空间的直接核对补充

用户指出应直接检查主目录源码后，重新核实实际目录名为 `/home/yjd/ros2_ws`（本机没有 `/home/yjd/ros2-ws`）。不是仅根据 ZIP 推断该目录内容：

- `diff -qr` 确认该目录的整个 `src/openarm_ros2/openarm_hardware` 包与隔离提取的历史包一致。
- 双臂 JTC YAML 与历史 ZIP 副本一致。
- 对 `src/openarm_ros2`、CAN 的 src/include、teleop 的 src、description 执行限定范围 Git 状态检查，未发现已跟踪修改；仅 `openarm/my_task.py` 为未跟踪文件。此结论不覆盖未检查的所有目录或作者身份。
- 整个工作空间不是干净 Git 工作树：build/install、缓存和其他未跟踪内容有差异，不能把其已有 install 二进制自动视作与源码一致或直接运行。
- `src` 还含 `openarm_can`、`openarm_description`、`openarm_teleop`、`f710_teleop`、`qnbot_cmd_bridge`、`qnbot_teleoperator`；另有顶层 `openarm_sdk`。它是完整历史环境的主要调查对象，不仅是硬件 cpp 的副本。

因此，该目录可作为历史源码基线直接取证；其硬件包与 ZIP 一致，不改变前述核心差异结论。其他执行入口、SDK 与已有二进制仍需分别追踪，不能因为同在该目录便认定它们均为厂家当前控制实现。本次没有 source 此工作空间、重新编译它或运行其程序。

审计时 PID 8938 为 `/opt/ros/humble/lib/controller_manager/ros2_control_node`。

- 插件类：`openarm_hardware/OpenArm_v10HW`，类型 `openarm_hardware::OpenArm_v10HW`。
- `/proc/8938/maps` 实际硬件库：`/home/yjd/openarm_skill_graph_demo/generated/j1_freeze_bridge_20261020/install/openarm_hardware/lib/libopenarm_hardware.so`。
- JTC：`/opt/ros/humble/lib/libjoint_trajectory_controller.so`；controller_manager 同为系统库。
- 硬件库构建目录：`generated/j1_freeze_bridge_20261020/build/openarm_hardware`，CMake 源码指向当前 `/home/yjd/openarm_ws/src/openarm_ros2/openarm_hardware`。
- 链接记录还包含当前 `openarm_teleop/src/controller/dynamics.cpp`。
- SDK **静态链接**自 `generated/control_validation_20261020/install_sdk/openarm_can/lib/libopenarm_can.a`，所以仅搜索进程中的 SDK `.so` 不足以溯源。
- 启动 YAML：`/home/yjd/openarm_ws/install/openarm_bringup/share/openarm_bringup/config/v10_controllers/openarm_v10_bimanual_controllers.yaml`，解析到当前源码树配置。
- 另一个参数文件：`/tmp/launch_params_2fx22bm5`；其中 robot_description 记录 right can0、left can1、CAN-FD、禁用激活回零、启用重力补偿、scale 1、ramp 8s、右臂位置积分开启、右 J1 重力上限 8Nm。
- 当前模型使用 `generated/v10_bimanual_stock_d435_gravity_candidate.urdf`，不是无相机的原始负载条件。
- 进程环境中 J1 freeze/unwind 实验开关为 0。离线 J4 候选不是本次识别的运行库。

这些证据确认加载库路径、静态 SDK 来源和构建输入路径；不等价于对每个二进制进行可复现构建证明。当前源文件可能晚于构建发生编辑，构建记录也不是密码学签名。离线检查未查询运行参数服务，不能排除启动后有人动态改过参数。源码存在某功能也不等于当时激活了该功能。

## 差异分类

以下“历史”专指上述交付 ZIP，不冒充厂家当前方案。后续修改目的依据代码注释及本地记录，作者身份不能仅凭差异判定。

| 项目 | 历史逻辑 | 当前后续逻辑 / 目的 | 可能影响及证据边界 |
| --- | --- | --- | --- |
| MIT Kp J1..J7 | 20,20,20,20,5,5,5 | 72,72,62,60,14,14,14；注释说明加强带载保持 | 改变刚度与静差，不能直接推断新增增益导致迟滞 |
| MIT Kd | 2.75,2.5,0.7,0.4,0.7,0.6,0.5 | 3.3,3.1,2.3,2.3,0.9,0.8,0.7 | 改变阻尼与响应；必须结合电机实际 MIT 实现 |
| 夹爪增益 | Kp15 / Kd1 | Kp30 / Kd2 | 夹持响应改变；不应无确认搬用带方块实验 |
| 位置目标 | 直接 `pos_commands_` | 位置模式仍直接 `pos_commands_`；另有 leader/effort 分支 | 支撑偏移并非硬件无条件加上的位置项，要区分上层生成器 |
| 速度目标 | `vel_commands_` | 位置模式仍 `vel_commands_` | 两代 position-only JTC 均可能为零；不能将零速度单独视作新增缺陷 |
| 前馈 | `tau_commands_` | `tau_commands_ + applied_gravity + integral` | 合力改变，历史依赖电机 PD 带载，不具有当前相同支撑 |
| 重力补偿 | 硬件 cpp 无模型重力项 | KDL 模型、ramp、限幅、每周期变化限制 | 模型和负载误差可能产生偏置；尚无充分因果证据 |
| PositionIntegral | 无 | 右臂位置模式加入限幅残余力矩，补偿静差 | 具有历史依赖，可能影响响应和反向；不能仅凭饱和认定根因 |
| 积分参数 | 无 | gains 12,12,10,12,3,4,3；caps 1.5,1,1.75,1.5,0.2,0.4,0.2Nm | J4 cap1.5Nm；启用条件含速度<=0.03rad/s、误差0.0015..0.08rad；不是普通恒定 FF |
| 支撑偏移 | 直接位置接口，不包含当前上层补偿式 | 旧试探使用 `q_ref_old + q_IK - q_actual`，原意保持参考与实际间支撑差 | 已有离线分析约1.18mm目标偏差；恢复原始硬件不自动修复上层目标语义 |
| 周期 | controller_manager 配置100Hz | 仍100Hz；状态发布50改100Hz，action监控50改20Hz | 配置相同不证明实际周期抖动相同，本次无新时序实测 |
| CAN反馈读取 | 每轮 refresh/recv | 反馈轮询门控及 fallback | 影响数据年龄和总线负担，需要匹配历史负载对照 |
| CAN发送 | 原 SDK发送路径 | bounded send、错误计数等后续机制 | 影响拥塞/失败处理；不能只看上层 JTC 判断交付成功 |
| MIT编码 | q16bit、dq/Kp/Kd/tau12bit | MIT布局及 Kp0..500、Kd0..5范围相同；SDK另增模式接口 | 模式扩展不表示试验改用了 POS_VEL；需区分代码能力与实际模式 |
| J3/J4 profile | DM4340，P12.5/V8/T28 | DM4340_48V，P12.5/V10/T28 | 范围名称不是供电证明；历史读取记录为V10，直接用V8会导致速度编码/反馈比例不匹配 |
| 激活 | enable 后无条件 `return_to_zero()` | 可关闭回零，实测状态初始化；当前启动回零 false | 历史实现可能激活即运动，不能直接运行以“试一下” |
| 停用 | `disable_all()` | 仍 disable，并有积分重置等 | 都不等于保留负载支撑；不能用停用作为保持替代 |
| 模式交接 | 简单原始接口 | 位置/effort状态、参考拷贝和积分重置 | 切换可能改变支撑；本次没有做在线交接 |
| JTC退出 | 应由当时 JTC/调用端决定，历史源码不足以证明取消细节 | 系统JTC保持最后参考；新增取消/保持包装 | 不能把程序退出当停机；旧库的取消策略也须核对具体ROS版本 |
| JTC容差 | stopped_velocity .01、goal_time0，无逐关节显式goal值 | 当前磁盘配置 .05、5s、逐关节goal .06rad | 与过去某次 .01rad 记录不是同一配置；成功状态都不能代替毫米级实际反馈 |

当前重力默认分关节上限为 [6,6,3.5,3.5,2,1.5,1.5]Nm，右J1启动覆盖为8Nm。此处仅记录，不修改。effort breakaway 和 gain blend 属于特定 effort/impedance 分支，不能算作 position-only 试探必然生效的补偿。

官方本地快照也不是交付 ZIP：其 arm Kp 为 [70,70,70,60,10,10,10]、Kd [2.75,2.5,2,2,0.7,0.6,0.5]，支持硬件参数配置增益，夹爪 Kp5/Kd0.1。应让厂家指认实际基线，而非自行选择“看起来原始”的一份。

## 独立恢复结果

已恢复 `logs/control_provenance_20261022_01/reference_ws/src/{openarm_can,openarm_hardware}`。只提取源码包，排除 Git/build/install/log，拒绝路径穿越和符号链接；没有执行归档中的程序。

在只 source `/opt/ros/humble/setup.bash` 的清洁环境中 colcon 编译，独立 build/install/log 全在审计目录：**2 packages finished [8.17s]**。CMakeCache 确认 `OpenArmCAN_DIR` 指向本次隔离 install，不是当前修改后的 SDK。此结果仅证明当前机器上两个历史包能编译链接；没有加载插件、打开 CAN，也没有验证完整 bringup、模型、固件和真实保持能力。

不能直接照搬旧安装目录：旧工控机绝对路径、SDK混用、激活回零、电机profile和相机负载均可能不匹配。若为适配而修改任一项，须命名为“历史基线兼容变体”并单独 diff，不能继续称作未经修改的交付原版。

## 尚不能得出的结论

- 不能断言 PositionIntegral、增益或 CAN 改动单独造成此前所有异常。
- 不能从编译成功推导物理兼容或安全保持成功。
- 不能从软件 FK 一致推导实体运动学精度已验证。
- 没有完整原始 IPC 镜像和厂家当前版本，不声称已经恢复厂家演示环境。
- 尚未对全部中间备份、所有 SDK 文件或系统 JTC 不同发行版本做穷尽归因；已覆盖当前关键执行路径，继续调查应限于对照所需证据。

## 最小对照验证计划（待用户确认，不执行）

1. **厂家版本确认**：提供正在演示的源码/commit、SDK版本、ROS版本、各关节电机与固件控制模式、PMAX/VMAX/TMAX、负载、MIT增益及上电/回零说明。比对历史 ZIP；禁止通过写 FLASH“匹配旧代码”。
2. **离线兼容核对**：比较完整 launch/描述/CAN ID/符号与 SDK 编解码；使用离线输入验证相同 MIT tuple 的字节，确认SDK来源。先解决 V8/V10 差异和激活回零风险，再形成明确的原版或兼容变体清单。
3. **批准后冷启动检查**：停止现有链路后单独启动候选，不热切换；双臂处于规定初始化姿态、远离桌面和方块。先核对加载路径和反馈，不自动启动既有抓取/遥操/试探。厂家必须明确此状态的重力支撑方式；不以 disable、清积分或退出进程冒充支撑保持。
4. **批准后单项响应对照**：先保留同一系统JTC和同一直接关节目标生成器，只比较硬件/SDK候选，避免同时换控制器与路径。固定姿态、相机负载、初始参考/实际状态、时长。先单独J4小幅正反向，再决定是否进行TCP试探。幅度、速度及限制在上机前写明，不沿用旧支撑偏移目标。
5. **记录与验收**：全程记录 reference/actual/error、目标tuple、数据年龄、周期、可得补偿和退出后至少10s漂移；比较方向、响应时间、比例、重复性和停止表现，不以JTC SUCCESS为精度证明。方向错误、反馈失效、持续追踪、超限或支撑不明确立即终止阶段，按候选已验证的保持方案处理；若没有可执行支撑退出途径，该阶段不启动。
6. **阶段结束即报告**：不自动进入2mm、视觉伺服、下降或抓取。若原始候选显著改善而当前版本重复出现同类异常，再逐项缩小到驱动、profile、增益或FF差异；不重新增加上层补偿掩盖问题。

当前状态：只完成离线溯源、快照、差异和两包隔离构建。运行系统保持原样；新的积分、动态卸载和保持算法开发暂停。

## 主目录工作空间进一步核对结果

补充证据：`logs/ros2_ws_history_20261022_01/`；生成脚本 `scripts/audit_ros2_ws_history_offline.py` 不导入机器人模块、不 source 工作空间、不访问设备。只调用 Git、readelf 和本地文件读取，写入新的审计目录。

### 源码一致性与历史

对本地常见源码/配置扩展名及 CMakeLists.txt，排除 build/install/log/.git/缓存，逐文件比对 ZIP 中对应内容：

| 本地目录 | 对应 ZIP 内容相同 | 内容不同 | ZIP 中无对应文件 |
| --- | ---: | ---: | ---: |
| src/openarm_can | 189 | 0 | 0 |
| src/openarm_ros2/openarm_hardware | 6 | 0 | 0 |
| src/openarm_ros2/openarm_bringup | 7 | 0 | 0 |
| src/openarm_teleop | 28 | 0 | 0 |
| src/qnbot_teleoperator | 29 | 0 | 0 |
| openarm_sdk | 20 | 0 | 0 |

合计279个本地文件一致。这是限定扩展名的本地文件到 ZIP 对应项检查，不是整个工作空间、全部归档条目或所有二进制的双向相等证明。

硬件 cpp 的 Git 历史只有初始导入及权限变更，没有之后的内容修改：初始提交 `36a5f4e`，`0f65eb6` 仅改 executable mode；`f11b976` 修改夹爪默认增益及默认增益数组第8项，未修改前7个臂关节增益。当前历史 arm Kp20/5并非本轮新增。该 Git 历史属于这份交付参考，仍不能证明厂家现在演示的文件内容或每次提交由谁借助何种工具编写。

### 不能混用的控制入口

| 链路 | 入口与实际执行方式 | 对恢复基线的意义 |
| --- | --- | --- |
| ROS2轨迹控制 | `openarm_bringup/launch/openarm.bimanual.launch.py` 默认 JTC；ROS2 hardware plugin -> 静态 C++ CAN SDK -> MIT | 与当前毫米试探链路最容易形成有限范围对照 |
| ROS2直接位置控制 | 同一 launch 可选择 forward_position_controller，仍经同一硬件插件 | 不是绕过硬件插件的另一套电机实现；无 JTC 时间插补/验收，不直接推荐切换 |
| MoveIt | `moveit_controllers.yaml` 指向左右 JTC action | 规划器不同不表示底层支撑控制不同 |
| C++遥操/重力补偿 | `openarm_teleop` 直接持有 CAN；脚本启动独立 binary | 与 ros2_control 对同一CAN不能同时运行；其重力补偿不在历史硬件 cpp 内 |
| Python SDK | 顶层 `openarm_sdk` 通过 `openarm.can` Python绑定直接控制CAN | 非 ROS2硬件插件使用的 C++ OpenArmCAN 链接包；不能因同叫SDK就替换混用 |
| qnbot Python硬件节点 | 导入 `qnbot_teleoperator.openarm.openarm_single_control.OpenArmBimanualController` | 当前源码树对应模块目录不存在；这个入口不是已证明完整可运行的替代基线 |
| forward -> JTC桥接 | `forward_position_to_joint_trajectory_bridge_node.py` | 默认20Hz、单点0.05s、变化阈值0.001rad、超时0.5s，含action/topic fallback；是另一上层执行语义，不宜混入驱动A/B |

历史 `功能启动说明.md` 同时给出默认JTC轨迹控制和外骨骼 forward_position_controller 两套操作流程，不能从目录存在某脚本就确定厂家演示使用它。需向厂家询问演示的具体 launch/可执行文件，不只索取“控制源码”。

**重要澄清：**历史 ROS2硬件插件没有模型重力项，但历史工作空间并非没有重力补偿。`openarm_teleop/control/gravity_compasation.cpp` 主函数设置目标1000Hz，发送 `{Kp=0,Kd=0,q=0,dq=0,tau=gravity}`，退出调用 disable_all；类构造默认500Hz不是主函数实际选择值。`controller/control.cpp` 遥操路径计算 gravity+friction，经关节到电机映射后发送MIT；follower.yaml当前摩擦系数 Fc/Fv/Fo为0，不能只凭计算函数存在就说存在非零摩擦支撑。以上代码存在不证明当时实际达到对应频率或精度。

因此不能把当前重力/积分关掉，同时启动这个历史重力程序来“恢复原版”：这会变成不同控制链路并可能造成两个发送者，且原程序退出会撤销驱动。厂家必须确认所展示的保持方式。

### 旧二进制与构建来源

- 原硬件及SDK的 CMakeCache、link.txt均指向 `/home/openarm/ros2_ws`，不是当前路径；支持“复制了旧环境构建产物”的解释，不能直接证明源文件到二进制的完整一一对应。
- 旧硬件 link.txt只含硬件 cpp object，静态链接 `/home/openarm/ros2_ws/install/openarm_can/lib/libopenarm_can.a`，没有当前新增的 dynamics.cpp。
- 旧硬件 build/install库 SHA256分别为 `cc62d28e8020f209954145b50a3f79630c2d588cd7e1265409adfc18dd3c8b98`、`af5d003cbf97bdc706d3c49b1d9c04f25aba9c65b40d1895b2da5891c560656f`。
- 两者 GNU Build ID均为 `4a20c0eea735df9a33319be600b2cd7ac49647b2`；`.text`、`.rodata`、`.data`、`.dynsym`内容相同。`.dynstr`不同，build库带RUNPATH `/opt/ros/humble/lib:`，install库不带；cmake_install.cmake明确执行RPATH_CHANGE为空。这些证据支持安装阶段元数据变化，**不支持只凭整文件哈希差异断言代码陈旧/混版**。未声称穷尽所有ELF字节差异。
- SDK旧 build/install `.a`整文件哈希相同：`cce886e39fd8a52ebbcc411faeb4738acb105b20e7eacf6580c39426e3090e69`。
- 没有执行旧库或旧Python绑定验证ABI；现有隔离源码重编译比直接运行复制来的install更适合作为候选基线。

### 对下一步的收敛建议

暂不增加控制算法，也不新增多种基线真机实验。优先候选仍为“历史源码重新编译的 ROS2 hardware+CAN，沿用系统JTC”，但启动及电机profile兼容性待确认。先向厂家核对三件事：实际演示入口、其文件版本/增益、当前固件profile及激活回零要求。若厂家演示实为直接CAN遥操，则另列原始直接CAN基线，不能宣称JTC候选已复刻厂家方案。当前所有结论为离线证据，无新增真机精度或停止能力验证。

### 用户重新上电后的重新编译

用户要求重新编译后，在新的 `logs/control_provenance_20261022_01/rebuild_02/` build/install/log 中执行干净编译，两包成功，耗时8.04s。构建前再次确认历史硬件包与 `/home/yjd/ros2_ws/src/openarm_ros2/openarm_hardware` 完全一致；仅source系统ROS，CMakeCache确认使用本次隔离install中的OpenArmCAN。

- 硬件库SHA256：`ee9fa6ad46d0d5eb1bdd201a9378493186127e94cbfed5d5901f663487029fec`
- SDK静态库SHA256：`119eb60bece4bef98c19ba4c25f7240ec643a9da388d9e5e8300ba59fdc2cab2`

此步骤没有修改历史源码、当前工作空间或运行参数。检查时旧launch PID8877、ros2_control PID8938仍存在；电机重新上电不等于电脑端驱动退出。本次没有终止它们或启动第二个驱动，未部署新库，未发送新的测试命令。激活回零及J3/J4编码兼容性问题仍未消除。
