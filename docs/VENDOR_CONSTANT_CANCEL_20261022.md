# 历史兼容版下垂位置恒定目标取消检查

日期：2026-10-22。用户批准此项限定真机检查。没有抬臂、微动、下降、夹爪动作、增益/积分/负载参数修改，也没有独立机械承托。不能把本次结果称作受支撑实验。

## 范围与实现

- 仍为PID25541加载的 `generated/vendor_control_compat_20261022/install/openarm_hardware/lib/libopenarm_hardware.so`。
- 本机软件包：JTC `2.53.1-1jammy.20260611.085003`；controller_manager `2.54.0-1jammy.20260611.082324`。
- 已安装JTC头文件区分当前位置零速度/加速度hold与成功后重复末点；未据接口注释推断全部取消实现。实际本次行为另以结果及反馈观察确认。
- 新增只用于诊断的 `scripts/check_vendor_constant_cancel.py`，默认只读，必须显式--execute；纯离线前检查在 `src/alignment/vendor_cancel_preflight.py`。
- 验证只有一个指定兼容驱动、没有其他动作客户端/trajectory话题发布者或活跃goal。左右臂反馈均须在本次近零范围（每关节绝对值<=0.25rad），采集至少2秒稳定且实际/reference差<=0.0008rad、新时间戳持续推进。它不是可执行任意姿态的通用接口。
- 复用已有constant_reference_goal和JtcExitTransport的UUID取消与结果确认。目标0s/4s均为当前reference，速度0；没有IK、坐标位移、hold替换、支撑偏移或新控制算法。
- 约0.5秒后只取消自己创建的UUID，要求terminal为CANCELED，随后独立观察超过10秒。观察期间实际/reference相对取消前变化>0.001rad即失败；没有沿用0.35mm软件FK作为唯一判据。
- 原保存轨迹执行器的物理禁用门槛未改，也没有伪造旧积分版所需遥测来通过旧审查。

## 尝试记录（均保留原文件）

1. `logs/vendor_constant_cancel_preflight_20261022_01.jsonl`：只读通过，没有发送命令。
2. `logs/vendor_constant_cancel_execution_20261022_01.jsonl`：最后一次预检查取到缓存帧，因时间戳未推进拒绝，**没有发送目标**。修正为等待一组实际/参考时间戳都推进的新反馈，不放宽条件。
3. `logs/vendor_constant_cancel_execution_20261022_02.jsonl`：恒定目标已接受，记录UUID时numpy.uint8不能JSON序列化，进入异常清理；清理正确取消该UUID并确认CANCELED。但缺少完整后观察，**不算检查通过**。
4. 修正为复用已有goal_uuid_values；`logs/vendor_constant_cancel_execution_20261022_03.jsonl`完成全过程。不是脚本内部自动循环重试，每次均新建日志并在前一次结果确认后重新检查。

离线测试：73项通过，含新增缓存帧拒绝及原有取消接口/UUID测试。首次两次测试收集命令错误覆盖ROS PYTHONPATH，导致导入失败；保留ROS路径后测试通过。这些离线测试不代替真机验证。

## 完整真机结果

- Goal UUID：`62dc3e8741004390bdfd8b231eee37e9`。
- 初始右关节reference约[-0.089456,0.093271,0.071908,0.116922,-0.105097,0.055886,-0.026894]rad。
- 取消回应return_code0且goals_canceling包含本次UUID。
- 终态status5，即CANCELED，error_code0。没有把仅收到cancel_reply当作物理停止证明。
- 终态后记录398组配对actual/reference，覆盖10.1849秒。
- 实际关节相对取消前最大变化0.00038147555rad，约0.02186度，一个位置编码量级。
- reference相对取消前最大变化0rad；没有观察到目标继续推进。

结论限定为：当前下垂附近、近乎无跟踪误差的恒定目标，在本次环境下可以确认取消并完成10秒反馈观察。不是运动中急停、抬高姿态受载支撑、所有异常退出或所有CAN新帧独立性验证；ROS状态与软件FK不能替代实体测量。

## 结束状态

诊断进程已结束；兼容驱动及右JTC仍运行，由JTC现有保持行为维持当前状态。没有disable、清积分、发替换hold或执行任何侧抬段。

本次不自动解锁 `execute_saved_joint_plan.py`，不自动执行已规划的三段路径。此结果可用于下一段有限侧抬的停止条件评审，不能把低负载下垂结论泛化为完整垂直抓取路线已安全验证。若批准第一段，还须单独记录正常幅度运动的参考/实际/原始CAN及目标到达，不自动返回或进入下一段。
