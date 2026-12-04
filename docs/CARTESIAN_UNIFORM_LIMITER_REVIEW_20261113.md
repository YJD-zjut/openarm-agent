# 七维统一缩放修复与一次X对照方案（2026-11-13）

已实现可切换的最小修复，编译及离线验证通过，未执行任何真机动作、ROS/CAN读写或现场状态检查。MIT、CAN、重力前馈、姿态控制均未改动。现有运行进程和旧可执行文件未替换。新构建目录 `/tmp/openarm_uniform_limiter_build`，历史构建目录保持原样。

## 算法与开关

DLS原始修正向量为`delta`，当前累计修正为`corr`。对所有非零`delta_j`计算：

```
rate_scale_j = rate * dt / abs(delta_j)
room_j = cap - corr_j  (delta_j > 0)
       = cap + corr_j  (delta_j < 0)
headroom_scale_j = max(0, room_j) / abs(delta_j)
s = min(1, all rate_scale_j, all headroom_scale_j)
corr_new = corr + s * delta
```

统一缩放同时考虑每周期速率和各关节沿当前修正方向的剩余累计空间；不再对累加后的corr分量分别裁剪。相对于原DLS，整个七维增量乘以同一个非负比例，因此`J*increment = s*(J*delta)`。浮点误差容差用于离线检查。

如果某一轴已在累计边界且delta继续向外，s=0，整个向量冻结；delta转向内侧时允许恢复。代价是一个轴可能限制其他轴的补偿速度，极端时不能继续收敛。本轮不增加重新分配、泄漏或自动清零功能。原有最终物理关节限位夹紧及其防积累处理保持；一旦该保护触发，最终命令比例不能保证，应停止本候选的性能评价。本次回放无此事件。

- 新算法：`correction_limiter: uniform_headroom`。
- 原算法：`correction_limiter: legacy_component`，仍是默认值，可在下一次有限进程启动时恢复。
- 原参数保持：rate **0.01rad/s**、cap **0.08rad**、deadband **1mm**、damping **0.06s**、alpha **0.3**、lambda **0.02**。历史defaults中的rate=0.02未改写，候选必须显式覆盖为0.01，不能仅使用defaults。
- 不应在运动中改开关，不清除corr或速度滤波状态。回退也使用最后保留的状态和发送参考，不能恢复旧姿态快照造成跳变。

## 改动文件

- `ros2/cartesian_outer_loop/core.hpp`：统一缩放函数及可选分支；原分支保留。
- `ros2/cartesian_outer_loop/node.cpp`：增加limiter启动参数与启动日志。
- `ros2/cartesian_outer_loop/defaults.yaml`、`README.md`：原模式默认值及用法。
- `ros2/cartesian_outer_loop/offline_check.cpp`：一万组速率/累计约束组合，以及正负边界向内/向外、零向量检查。
- `ros2/cartesian_outer_loop/limiter_replay.cpp`、`CMakeLists.txt`：直接调用生产Loop的文件回放程序。
- `scripts/summarize_uniform_limiter_replay.py`：原始反馈固定的两算法对照图及统计。

变更前核心文件副本保存在 `results/cartesian_outer_loop/uniform_limiter_20261113/source_before/`。

## 验证结果

构建：`source /opt/ros/humble/setup.bash`，随后cmake配置和build到上述独立目录。生产节点、offline_check、limiter_replay均编译成功。

`offline_check`通过FK/Jacobian、IK、开环精确参考、死区、阻尼、累计限制、warm seed连续性、编码code一致性及新增约束边界检查。原有合成位置对象验证只是软件检查，不视为本平台性能证据。

回放直接使用 `logs/cartesian_X_closed_20261112_01.csv` 的全部3199行原始q_ref/q_actual/dq_actual/dt。旧、新Loop使用相同历史初始corr/filter。首行位于死区，故post-step corr等于pre-step corr；滤波初值通过首行LPF反解，避免第一次速度滤波重复。每周期重新累计各自corr，不能把新算法corr每行替换成旧日志corr。

|项目|原算法|统一缩放|
|---|---:|---:|
|30–40s有效修正样本|313|313|
|合成Z修正与当时Z误差反向|53|0|
|合成XYZ修正相对原DLS最大夹角|82.255°|约0.0000015°（浮点误差）|
|全程最大绝对累计修正|0.052740rad|0.048140rad|
|最大单轴修正速率|0.010000rad/s|0.010000rad/s|

旧Loop重算corr与历史记录最大误差 **2.81e−16rad**。新Loop每步验证`increment=s*delta`、速率约束、累计约束，均通过。30–40s的313个有效样本均受速率约束；全程没有累计剩余空间成为更紧限制，没有s=0、关节限位夹紧或累计越限。历史数据因此不能覆盖实际触顶情况，触顶逻辑由离线边界测试覆盖。

统一缩放的累计趋势并非各关节都更小：例如J1最终corr约0.04814rad，原算法约0.04006rad；J3最终新旧符号也不同。此结果来自长期重复输入同一历史误差，不代表真实新控制下也会出现相同补偿。不能按新的cmd配合旧actual计算“新控制真实跟踪误差”，也不能从此回放宣称新X行程、返回残差或Z峰值是多少。

所有XYZ修正图表示 **J*increment的单步局部几何修正**，并非实际TCP位移。已有CAN确认的J4明显wire–actual迟滞仍然成立；本修改只消除限速器额外引入的方向扭曲。

产物目录：`results/cartesian_outer_loop/uniform_limiter_20261113/`：

- `comparison.pdf`及PNG：合成XYZ修正、方向夹角/限速比例、七关节逐周期增量及全程累计趋势。
- `fixed_feedback_replay.csv`：完整3199行，两算法delta、increment、corr、cmd及速率/剩余空间/最终系数。
- `summary.json`、`offline_check.json/txt`、`replay_check.txt`及SHA256。
- `candidate_UNBOUND.yaml`：execute=false、0.01rad/s、其余既有参数；保留历史最后seed供审查，但actual/wire初始绑定为空，不能直接执行真机。

## 一次有限X往返对照（尚未执行）

候选仅改变limiter，不改轨迹、运动时间、姿态、负载、底层MIT、重力及其他外环参数。沿用原X名义轨迹：0–12s初始保持、12–20s X+20mm、20–32s保持、32–40s返回、40–52s保持，加末尾12s外环保持，约64s；其后10s独立被动保持。只做一个候选往返，不自动重复、追加Y或恢复抓取。

执行前需核实实际现场净空（用户先前声明周边无障碍，但本轮没有新的现场证据）、电源/驱动/控制器状态、完整新鲜反馈、实际负载、当前q_actual与最后wire、最后corr/filter。不能把11月12日PID或快照当成当前状态；不能因进程不存在认定电机已停。保留实际末次补偿指令，fresh binding通过现有规则核对首命令code，不能清零或以实际位置直接重置参考。若操作者已重新上电或改变姿态，应另行准备进入测试状态的方案，不能重放历史seed。

原始X对照是11月12日的legacy日志（X19.504mm、返回1.534mm、Z最低−5.804mm、最高+2.652mm）。当前实际初态和接近历史可能不同，必须记录并评估差异；不匹配时只能作一次探索性改善检查，不能报告严格同条件改善百分比或可重复性结论。本方案不暗中追加一轮legacy运行来凑配对。

保持原独立CAN guard、参考误差/反馈/速度/周期/关节保护和停止保持逻辑，日志新建不覆盖。记录：

1. 完整CSV及双时间戳原CAN；七轴nominal/wire/actual、dq、corr、过滤速度/阻尼、dt、状态与中止原因。
2. 全程X/Y/Z目标与实际FK，实际X行程、正负Z峰值及时间、返回三维残差、动态RMSE和稳定时间。
3. J4 wire−actual峰值、持续时间与积分；七轴0.1°响应时刻及运动进度差（只是描述指标，非纯延迟辨识）。
4. 末端姿态变化、修正速率及headroom限制触发、joint clamp、最终10s固定命令与实际保持。limiter比例可由保存日志及同一生产代码回放重建，无需另开控制进程。

初步保留条件：X行程仍接近20mm（17–23mm仅作宽工程窗口），最终返回norm<=2mm，终点误差和保持没有明显退化，无新增振荡或姿态漂移；最大负Z应有清晰减小，且不能以正Z或Y耦合恶化换取。可把负Z幅值较历史减少约20%（至约4.64mm以内）作为一次探索性筛选目标，**不是安全限值、统计显著性或最终抓取验收标准**；实际允许运动包络取决于执行前确认的现场净空。记录最高正Z并与+2.652mm及整体XYZ指标一起复核，不只挑负峰值。仅一次实验不能证明自然波动之外的可重复改善。

停止条件：现有任一guard触发、反馈异常、方向异常、新增振荡或保持恶化，立即结束本候选，保留最后命令与post-stop记录，不自动切下一组、清补偿、返回或disable。累计cap或物理joint clamp介入时结束该候选的性能验证，不放宽边界；停止发布不等于立即机械刹停。无清晰收益也结束本轮，不继续扫rate或MIT增益。

## 单独保留的下一候选：整臂名义轨迹时间推进

只有本修改无明确动态收益时再研究，当前**仅离线概念，不编码、不部署、不与本次混合**：以各关节实际`wire−actual`跟踪误差构造平滑公共推进系数`v_phase∈[0,1]`，对整条名义参考使用同一个相位时间`tau`，`tau_dot=v_phase`。重要关节滞后时让整臂名义轨迹统一放慢，避免各轴分别冻结；反馈采集和位置闭环仍按真实控制周期运行。

门槛不能凭J4峰值2°直接指定：其32s时已有−0.437°静态偏差，需区分正常姿态保持误差与新增动态滞后，离线确定减速/恢复的平滑区间。须检查低速或暂停时位置积分继续累积的影响、是否卡在无法消除的稳态误差上、恢复是否突变，以及数据量和总实验时长增加。相位只前进、不跳过段、不把输出限位或错误反馈当作继续运动许可。历史反馈回放只可评估系数连续性/边界，仍不能预测新动作后的真实电机动态。此候选保持独立，待本次有限验证结果后再决定是否需要。
