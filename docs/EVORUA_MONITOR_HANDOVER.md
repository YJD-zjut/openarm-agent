# 监工接管导航 · 2026-12-17

权威上下文在[管理中心监工同步记录](https://github.com/YJD-zjut/RUA-experiments/blob/main/management/monitor/CONTEXT_20261217.md)。先核管理中心最新WORKFLOW、R01及问题台账，再查实际分支源码。组织V1.0/设计V0.2与生产验收分开。

本次核对默认master=1c48433，最新research/r01-contact-candidate=c598c36，research/r01-b4-offline=0d7757c。研究候选并未合并默认生产；OpenArm既有现场分支和部署独立，不能因Panda仿真候选更新而切换真机代码。

最新WORKFLOW及R01 §10.24开放本地隔离仿真自主研发，包括已有本地模型推理、物理积分及后继研究，不以监工在线或L3事前签字作为隔离候选开工条件；保留独立保护、原档、轻量登记与新ID。正式基线替换、重大科研结论/监督/生产采纳仍按独立复核、七维审查和东哥裁决。真机、远端资源、正式训练、付费及共享生产依专项授权。本条按范围更新历史冻结表述，不改变旧实验身份或物理保护。

监工是第二研发主体，并非所有开发必经审批节点。B6双只读请求误拒已记录CAP-006/ASM-015/PAR-012；B7仅单场景开发成功报告，接触反馈和批次两项同时改变，不能推断单变量收益、稳定成功率或泛化。本轮没有独立验收全量B7原档。后续按具体科研问题复核，不重复泛化平台建设。

代码入口：simulation/r01_a11.py的trial/Local、r01_d046.py的Window/verify、r01_session.py及ledger/worker、独立r01_a11_score.py。B7新入口r01_autonomous_b7.py，仅研究分支存在；共享数值实现与OpenArm控制路径保持本体边界。

涉及OpenArm仍须读[专项规则](openarm_history/OPENARM_OPERATING_RULES.md)。其中物理状态及旧架构说明有历史日期，不能当当前状态；本次没有修改控制、标定、服务或运行时权限。
