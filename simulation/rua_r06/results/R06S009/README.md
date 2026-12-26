# [HC] R06S009 · 完整自主集成负结果
Scientist设计/执行/自核，Monitor待独核。固定81f7f1a5，单次全新会话。transfer信号在首carry首步采样后变化，可选monitor_next_move已呈现，未被模型选择。不能计自主监视或动态制动收益，也不因未用工具否定自主性。

模型自主移动到TCP z0.16、再到0.06，close 12步至62步，工具当时报告empty=false/supported=true/opposed_recent=true。随后自主请求提升到(-.044,.136,.13)，第1控制步第6子样本触发load continuity unknown；worker实际1步，原保护锁定。此先前闭爪事实不证明可靠承载，后续unknown也不直接证明模型或Harness单方错误。3已核动作前缀，末carry未知，无后续身体写入。14主请求207444 token，自动旁路原请求响应保留原包，模型最终如实报未完成及状态未知。原分母保留，不自动重试。

原件runs/1a9b940ddb0b473ca162b38712f078dd由Scientist保管，71件摘要、45件便携包，二副本未核。quarantine.json校原wire/费用/操作身份/10帧流（9帧在已核前缀实际收取），不冒充完整正常score。cache/decisions只读复算。命令 python -m rua_r06.quarantine runs/1a9b940ddb0b473ca162b38712f078dd runs/R06S009-shadow.jsonl。监督资格空，禁止把unknown末段作认知负监督。

下一分析针对闭爪→提离的时序指接触、支撑、几何与实际位移，先查原件，不预设需要加闭爪、放宽保护或批量重复。原D001/D002只验证监视接线，不能替代本完整自主实验。冻结E06不改，新接口仍处候选验证状态。
