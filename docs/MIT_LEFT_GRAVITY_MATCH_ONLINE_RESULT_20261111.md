# 左臂对齐右臂重力前馈：固定参考在线对照完成

操作者明确要求按当前安全姿态直接切换。实际未停用位置控制、未重启PID8433、未同步或清零位置参考，也未发送新位置轨迹。确认现有7个effort接口空闲后，使用已安装的forward_command_controller/ForwardCommandController（left_gravity_effort_controller）转发FF，C++进程PID13887复用与右臂逐字节相同的GravityFeedforward头文件：左URDF链、scale=.75、启动2秒渐入、每周期.04SDK单位变化及[6,6,3.5,3.5,2,1.5,1.5]限幅。原Kp/Kd、名义零vref、位置控制器及100Hz硬件更新不变。

这对齐的是实际MIT控制输入的重力前馈功能，不是把正在运行硬件插件的gravity_enabled标志热改为true。当前原硬件插件左native gravity仍false，tau_commands由现有effort接口接入上述算法；右臂此前是在硬件write内计算。左C++桥接进程以100Hz使用joint_state_broadcaster的实际位置，ROS传递有时序差异，动态一致性仍需检验。这个路径避免停机换库及参考重置，适合本次同参考静态对照。离线另行编译的native左重力候选没有部署。

一次受控对照：先接入力矩转发但保持FF零并观察3秒，核实原位置参考/增益/速度及真实CAN FF不变；随后启用重力、2秒渐入，观察保持12秒，再独立观察10秒。七轴state1、原参考码全过程不变，末段实际波动最多1code，无监测fault。没有自动重试、其他候选、增益或摩擦/积分补偿。切换会因前馈生效产生小幅实际关节运动，不能称机械臂全程未动；未发新位置命令才是准确表述。

| 关节 | 原误差(°) | 重力前馈后误差(°) |
|---|---:|---:|
| J1 | +1.033 | +0.696 |
| J2 | −0.656 | −0.656 |
| J3 | 约0 | 约0 |
| J4 | +3.082 | +1.661 |
| J5 | −0.014 | −0.008 |
| J6 | +0.175 | +0.189 |
| J7 | −0.654 | −0.393 |

J4误差绝对值减少约46.1%，J1约32.6%，J7约39.9%。J6变化0.014°小于一个位置码约.02186°，不宜按百分比夸大为明确退化。J2没有明显改善。此为一次固定参考的配对静态结果，不是重复性统计、完整轨迹RMSE改善或最终抓取/ACT验收。没有重置参考，改善不能解释成启动时把目标改成了实际位置。

CAN实际FF均值约[.7780,−.1451,−.00684,1.6205,−.02686,−.12454,−.31013]SDK单位；根据实际末姿态计算的.75重力约[.7907,−.1250,.00274,1.6234,−.02430,−.12317,−.30850]，各轴差值在编码量化校验范围内（两LSB以内）。这证明FF真实传到MIT报文，不只依据配置值推测。保留量化偏置，名义零不等于报文解码值数学上精确零。代码模型/渐入/限幅/符号/非法输入离线验证通过，源文件审计left_gravity_match_online_review.json。

结论：重力承载确实贡献左臂一部分稳态位置误差；前馈改善明确但未消除误差，尤其不能据此宣称小位移死区、方向迟滞或返回残差已改善。下一项任务应复核固定局部轨迹，不能恢复下降抓取或ACT，也不继续盲增Kp。本轮不自动执行新轨迹。

当前保留新FF配置：PID8433原硬件驱动、PID13887重力节点、JSB/left_forward_position_controller/left_gravity_effort_controller均active，enabled=true，显式freeze参数false。当前只验证固定姿态，原zero-FF执行器不能直接复用：它们会正确拒绝非零FF。后续动作需采用这个FF配置的匹配监测与新的计划。不要在在线桥接仍生效时启用native重力，否则会重复相加。不要通过杀掉节点或卸载controller假定已归零，effort接口会保留最后值。

回退入口为/left_gravity_match_node enabled=false，代码提供2秒平滑撤出；应监测并确认七轴FF回原零码后才停节点或卸载effort控制器。本轮未进行真机回退验证，不把它记为已commissioned。异常可freeze=true锁存当前输出，不自动切下一组或突然清零。

记录logs/left_gravity_match_online_20261111_01/outcome.json、receiver/raw_can.jsonl；原始SHA256 f74d52379c602eb94f0355da0c8efefb273f9634a44bd2031902ee415851c8de。results/mit_diagnosis_20261111/left_gravity_match_online_result.json为摘要；generated/stage3_left_gravity_match_20261111/staging/online_deployment_manifest.json精确区分online桥接已部署和native候选未部署。原无FF配置及全部旧日志保留。
