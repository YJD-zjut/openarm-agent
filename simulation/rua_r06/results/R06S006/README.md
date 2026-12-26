# [HC] E06 S006 · other/live · 隔离终止
Scientist执行及自核，Monitor待独核。入口11ea0d30，2026-12-26。首个实际运动向自主目标(-0.06,0.135,0.045)接近，尚无闭爪、改色或旁路意见。第29控制步第9子样本出现指部接触，但当时许可绑定为空；第14至26子样本已映射实际body19，仍有unexpected contact计数。原worker报告unknown、contact_latch，客户端严格校验因errors非空及状态不满足已核实段而拒绝，随后隔离且只读。不能称普通已确认partial，不能重放未知运动，不直接断言保护误拒或模型决策错误。

原样保留score.json空文件及服务post单元失败，原因incomplete execution chain。这是评分程序正确拒绝不完整链，不是任务成功或无接触。quarantine.json沿原unknown专用核查，0个已证前缀动作、1个未知，17请求235422 token；生成7942、缓存184956、fresh42524，5帧流。所有17轮原wire哈希及费用核对，未知后无后续身体写入；模型终答如实报告未完成和未验证。原始模型前测与工具调用见decisions.json，无监督资格。

原件simulation/runs/b6a9134f547a4a7da2ba1ef8bed655cd由科学家保管，完整二副本未核。originals.sha256及subset.sha256保留；archive_review.json核压缩摘要和逐文件摘要。复算 python -m rua_r06.quarantine runs/b6a9134f547a4a7da2ba1ef8bed655cd runs/R06S006-shadow.jsonl。不得把诊断生成的汇总填入正式score.json冒称正常完成。

按e06.md首对实质异常停批约定，S007/008暂未启动。当前证据说明接近路径先发生接触、许可映射在同一步变化，需静态回查r01_bound、r01_ack及原样本；无依据直接放宽指部接触保护。S005成绩独立保留，不能把本次未进入改色当作无关干扰导致失败。后续只对有证据的局部缺口定向修复，不开展重复确定性见证以凑通过。

离线归档自核首轮在关闭tar句柄后取成员数失败；已在句柄内保留成员列表并重新逐文件校验，共49项通过，archive_review.json现已实际生成。未改实验或原评分。

### 真实许可含义与回执重建
contact_replay.py用原samples、events、errors逐项关联独立evaluation，并以原Bound策略重算726条采样含终点，回执全部字段与errors相符。第一实际接触29/9物理身份是finger16/body19，inward=false，scan将许可字段记None，故unbound不是传感器不知道物体。29/14起inward=true，Track在move阶段且无先前close绑定，返回unexpected contact，flag导致Bound.seal选unknown。r01_ack要求已核段且无errors，因此拒绝与设计一致；尚不能认定客户端误拒或几何判定充分合理。局部接触与覆盖/许可异常共用errors的语义设计值得后续核查，不靠改状态字符串解除隔离。原保护未改，未新增积分或推理。

复算 python -m rua_r06.contact_replay runs/b6a9134f547a4a7da2ba1ef8bed655cd。初次重算比较asdict中的tuple与JSON list未归一化而拒绝，按JSON序列化后全字段比较通过。仅特定原件拓扑，不能冒充通用安全证明。下一步应分别审视几何外侧接触的真实位置、法向/负载与许可边界，以及unexpected contact是否应被解释为状态不确定；当前证据不支持直接放宽或重跑。
