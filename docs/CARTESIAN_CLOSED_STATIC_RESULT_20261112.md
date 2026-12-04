# 首次固定目标闭环完成

一次获批32秒三维位置闭环已完整执行，1600条CSV，原MIT/零速度参考/native gravity不变，限位饱和样本0。目标七关节IK参考全程固定；外环只改变位置累计补偿及反馈阻尼。独立CAN父/子进程均无fault，232144原始帧，wire Kp/Kd/vref逐帧验证不变。原hardware PID9969继续使能，外环进程已退出，保持补偿后的最后命令，无返回、清零或自动下一轮。

编码器FK误差范数14.532mm降至末2秒均值.914mm；末XYZ误差[.275,.319,.811]mm，末XYZ跨度[.025,.056,.022]mm。首次连续1秒处于3/2/1mm内分别约1.36/3.78/5.20秒。停止后独立10秒保持通过，最大一码；原始记录末端（外环停止更久后）误差仍约.905mm。未观察到明显持续振荡，但这是一次定点实验，不证明独立重复性或XY性能。

最大关节位置累计修正.020724rad，低于.08rad上限；max指令-实际误差.049427rad<.06原门槛。实际末端姿态相对初始最大变化3.212度（最终2.319度），说明三维位置纠偏有姿态耦合，后续抓取需评估，未引入6D控制或新增保护门槛。以上均模型/编码器结果，不能宣称真实TCP亚毫米精度。

本次实际执行的core.hpp/node.cpp已另存results/cartesian_outer_loop/source_versions/closed_static_pre_resume，SHA与原closed_static_review完全一致。成功后仅新增两个显式接续参数initial_correction_rad/initial_filtered_velocity_rad_s，默认均零；同一模型/参考/配置下复用上次corr与滤波状态，启动时检查恢复后的q_ff+corr-damping*filter是否严格重现当前wire码，不能直接把nominal q_ff当当前wire。原开环禁止非零外环状态。新版本仅编译、原生回放和独立DDS模拟验证，未运行新真机动作；旧外环实验来自保存的pre_resume源版本，不混为同版性能证据。

原生验证包含接续状态与连续运行命令等价、错误累计上限拒绝；独立DDS模拟包含非零接续起点和stale guard零发送，全部通过。raw数据为logs/cartesian_closed_static_guard_20261112_01/receiver/raw_can.jsonl；外环CSV为logs/cartesian_closed_static_20261112_01.csv。

当前状态results/cartesian_outer_loop/closed_static_resume_state_20261112.json，保留nominal参考、corr/filter及真实wire参考，恢复计算的七关节编码与最后wire完全一致。下一次拟64秒Y闭环验证：12秒保持、8秒Y+20mm、12秒保持、8秒返回、12秒保持、12秒额外保持；保留当前补偿并使用原A的Y参考段，未执行/需新确认。参数results/cartesian_outer_loop/Y_closed_resume_parameters_20261112.yaml，方案Y_closed_resume_review_20261112.json。当前实际初态不同于开环A，故此项是任务可行性验证，不能当严格同初态开闭环改善百分比对照。
