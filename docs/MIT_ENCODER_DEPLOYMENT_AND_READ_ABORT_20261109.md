# 编码器诊断：低位交接成功，有限读取在第1项后结束

## 当前状态

候选`generated/stage3_encoder_observer_20261109`已实际加载，驱动PID27395。原PID15708已在确认右7关节及夹爪state0/静止后停止，没有热替换运行库。原控制源码/增益/模式/前馈未改变；原三控制器及J2/J3增益控制器均已激活，左臂仍unconfigured。当前右臂使能保持低位，无新运动。

部署审计：`results/mit_diagnosis_20261109/encoder_readiness_review/deployment_and_read_abort_audit.json`。候选manifest的离线标志是归档状态，不能据此否认实际部署；本审计及进程映射给出实际状态。复用启动checker输出中的original_J2_Kp66_rollback是历史固定标签，不是本次回滚或库身份；以实际映射和哈希为准。

## 本轮执行

用户在说明“低位交接候选驱动，再进行14次有限静止读取”后指示继续。交接前重新核实低位及静止，调用原硬件生命周期inactive，经全部8电机state0且静止确认后停止旧进程；仅启动新候选到unconfigured，再运行已有启动检查。14秒启动保持和独立10秒七关节保持均通过，无增益变化或新任务轨迹。

有限读取只发送了J1 RID80一次，得到有限float值约−0.01131749；原始回复01003350006d39bc。独立观察器捕获回复，但此前捕获的0x7ff请求数为0，按既定规则报unexpected_parameter_reply并退出；读取器检测独立观察器已退出，没有发送剩余13条，也没有重试。不能将1/14称为验证通过。

这暴露了发送与独立接收关联方案的缺陷：我此前假定其他SocketCAN接收器必定先看到本次请求回显，再看到回复。当前实际数据不支持这个假设。独立日志在回复处终止，不能唯一确定是请求没有回显、回显晚于回复，还是其他接收原因。读取器成功send及主机提交时间、随后收到回复，都已保留；提交时间不是物理总线发送时间。CAN接口读取状态为ERROR-ACTIVE，tx/rx错误计数0，不据此认定驱动、机械臂故障或电流限制。

## 停止后的复核

独立10秒被动保持通过：七关节state1、参考固定、实际跨度最多一码，最大普通反馈间隔约12.70ms；线上Kp/Kd仍为原值。ROS bag关闭并保留，8915条/joint_states中各关节位置范围最多一码，未观察到旧解码风险中的约−12.48rad伪位置。这个结论只覆盖已记录ROS样本和一次查询，不代替完整实时保证或14次通过。

本轮没有方向迟滞、输出端位置差异或跟踪改善的新结论。只有J1 p_m一个值，不能据此说明整臂误差根因。

## 后续范围

本次有限读取轮结束。不自动重启、再读、放宽门槛或运行Y轨迹。下一步只离线修正配对方式：独立观察器需使用有来源标记、可核对成功发送结果的请求记录，容纳接收事件的实际顺序，仍拒绝未预期字段、重复和超时；区分主机提交、独立回复接收与可获得的发送回显，不能伪造物理同步。修复后才提出新的有限读取方案，保留本次失败日志。

## 证据

- `logs/encoder_low_deactivation_20261109_01/`：低位禁用与state0确认。
- `logs/stage3_recovery_hold_20261109_172229/`：原启动checker结果及CAN。
- `logs/encoder_static_independent_20261109_01/`：独立原始帧及失败结果。
- `logs/encoder_static_reads_20261109_01/`：唯一一次请求、回复、前后反馈和异常结果。
- `logs/encoder_static_20261109_rosbag/`：实际ROS状态。
- `results/mit_diagnosis_20261109/encoder_readiness_review/`下candidate_startup_independent_hold.json、after_read_abort_hold.json、ROS_during_one_read.json。
