# 开环A首轮：初始保持中止

一次获批开环A在约8.16秒停止发布，原因是节点收到被动监测不可用/故障/过期。CSV共407点，最后8.1202秒；七关节q_ref/q_published全程固定，实际跨度至多一码。尚未进入X/Y，不能作为有效轨迹A，也不能评价闭环算法。底层PID9969继续在观察位使能保持，原MIT与原生FF不变。停止后独立10秒静止检查通过。

本次新增guard的finally先发布停止心跳、再保存raw；收到SIGINT时rclpy上下文已关闭，发布异常令raw缓存丢失。这是我方实现缺陷，不能补造数据或声称已定位原始触发原因。既有ROS CSV保留。修复仅涉及退出日志：先保存raw/outcome，再尝试ROS清理；清理异常另记；首次监测故障立即记critical event。无门槛变更、无增益变更、无自动运动重试。

离线注入invalid-context双异常验证通过。仅一次12秒新guard被动监听验证完成，raw/outcome/cleanup均保存，无fault、无cleanup错误、零CAN发送；不构成运动通过或原触发已定位。结果logs/cartesian_guard_save_validation_20261112_01。

新起点与原基线相差小于.003rad，参考固定；同一A约104秒开环重试方案results/cartesian_outer_loop/A_open_review_20261112_v2.json已绑定新反馈与修复代码哈希，尚未执行/待新确认。旧审批已消耗，不能重放旧review或自动进闭环。
