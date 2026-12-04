# 开环A第二次尝试：主机接收延迟定位与接收复用

本次获批重试在约12.8秒停止，刚进入X outbound约.8秒，理想参考X增加.148mm；Y尚未执行。有效A仍0，不能评价20mm行程或闭环性能。CAN最终码是部分X参考，不再是原A起点；没有自动返回/清零/重试。PID9969底层保持使能，原MIT/零目标速度/native gravity不变。停止后15.74秒原始反馈保留，末10秒state1/固定参考/实际跨度至多一码；另一次独立10秒静止检查通过。

首次触发为J7 host间隔30.200965ms>25ms，配对内核间隔9.072823ms；kernel-to-user由.056529ms升至21.183633ms，RXQ丢包0。定位为本监测进程内核收包之后的用户态读取延迟，不支持把该30ms当作电机反馈中断。调度/GIL/GC的具体贡献尚未唯一确定。原始日志logs/cartesian_A_open_guard_20261112_02/raw_can.jsonl与critical_events/outcome/cleanup完整保存。

修复：cartesian_outer_passive_guard.py不再同时做CAN接收和ROS轮询；复用既有left_can_receiver_process.py的独立接收进程、原Watch监测器、双时间戳、有限缓存、有限接收阶段GC延期。旧Receiver只增加可选bus参数，默认can1保持不变，右臂传can0。ROS父进程只读取IPC快照并发心跳；原25ms/100ms速度窗口、60ms父调度/节点、100msfreshness、.06rad误差门槛不变。未修改CAN编码、hardware源码或参数。

离线：父进程阻塞200ms时接收子进程持续处理；历史真实30ms host gap回放仍按原门槛halt，未被忽略或改用kernel时间通过。报告results/cartesian_outer_loop/independent_receiver_offline_20261112.json。一次12秒纯监听验证18144帧、父/子fault均空、cleanup正常、CAN发送0；未执行新运动。记录logs/cartesian_independent_guard_validation_20261112_01。

下一次方案：从当前保留wire参考4秒平滑恢复原A参考，再执行原A和12秒额外保持，共107.98秒。实际量化wire参考到原A的模型XYZ差约[-.033,-.126,+.304]mm；不能把理想X+.148mm当真实TCP移动。轨迹首码严格匹配当前参考，原/实测偏置包络限位与参考速度/加速度检查通过。CSV与新接收程序哈希密封于results/cartesian_outer_loop/A_open_review_20261112_v3.json，尚未执行，具体新确认待给出。下一次C++启动必须显式覆盖reference_csv为新方案CSV，不能沿用defaults中的旧A首点。
