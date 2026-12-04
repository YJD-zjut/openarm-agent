# 编码器诊断前：一次回低位方案

## 待确认的执行范围

仅执行一次56秒平滑回位，随后12秒保持及独立10秒被动复核。保留当前v4/PID15708的原增益、前馈、名义零速度输入及原监测门槛，不发送参数查询，不停用电机，不切换驱动，不开始Y诊断或自动重试。异常时保留最后参考并记录；停止发布不等价于立即物理停止。

新3秒被动捕获为`results/mit_diagnosis_20261109/encoder_readiness_review/parking_prepare_capture.jsonl`，4799帧。七关节及夹爪state1，参考固定，普通反馈静止检查通过。使用当前实际位置及保留参考作为起点，只复用历史低位目的关节向量，不复用旧起点或清除保持误差。

## 离线检查

七关节参考和实测初始误差平移包络逐样本均通过硬限位检查；目标保留0.02rad关节余量。56秒五次平滑时间律，50Hz，最大连续参考速度0.034895rad/s（约2.00°/s），最大连续参考加速度0.001919rad/s²；量化后最大单步2码，对应0.038148rad/s，低于既有0.05rad/s参考速度上限。该加速度是参考曲线指标，不是真实关节加速度保证。

模型参考TCP从约[417.2,−137.9,445.1]mm到[−8.7,−159.4,97.2]mm，是大范围回低位，不是局部XY动作。模型高度不等于独立测得的真实TCP高度。沿参考与初始误差平移包络的全部样本，原0.75重力请求未超过已有力矩帽；不证明实际动力学完全符合模型。区域按操作者已有声明为空旷调试区域，不额外引入碰撞场景建模。

原速度、反馈新鲜度、参考误差、硬限位、位置窗口速度、发布时序和夹爪保持保护保留。执行前再核对实际起点与捕获差异不超过原0.003rad、参考代码完全相同、原运行库及参数哈希一致；不匹配则不运动，不重置参考以通过。

## 已封存文件

- 方案：`results/mit_diagnosis_20261109/encoder_readiness_review/parking_plan.json`
- SHA256：`50b7f8aaf43362ff48fc5c1a81c00045d003d614369de805943fefe7bebd1323`
- 摘要：同目录`parking_plan_summary.json`
- 离线生成器：`scripts/prepare_encoder_handoff_parking.py`
- 一次执行器：`scripts/run_encoder_handoff_parking_once.py`，复用既有ready版执行器，只绑定本次目的标识，未放宽门槛。
- 编码范围：`results/mit_diagnosis_20261109/seven_joint_drive_registers.json`，不能在运动期间重新主动读取。

生成器与执行器语法编译通过；没有执行器运行记录，因为尚未获得此具体回位方案的确认。原AGENTS.md要求“All new hardware trajectories and hardware gain changes require the user's confirmation.” 此处确认只针对上述一次回位及保持复核，不能作为候选部署、再次运动或参数变更许可。
