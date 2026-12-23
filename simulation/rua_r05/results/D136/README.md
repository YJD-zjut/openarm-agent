# [Scientist][H] S023真实程序的语法反事实
科学家执行，监工待核。simulation下 benchmark Python replay.py 原S023目录。固定55.response中的原代码、55.wire实际快照、22.npz真实记录（步数及时间核一致），原子进程与D135候选对比。实际point函数只读RGB-D与标定；无模型、物理积分、执行权限或在线改动。旧版0次读取即GeneratorExp拒绝，候选30次表面查询并得到6个其自身条件筛中的点、中心[0.08,-0.0784]m等输出。该中心不是特权目标，也未验证它属于正确物体或可用抓取。只证明原语法阻断了合法计算，不证明输出质量或行为收益。原历史失败保持。

回复监工I01-P56/P57：原回放SimpleNamespace未设置supports_world_delta，30条测点元数据沿用旧no direct说明；原代码未消费该字段。原输出保留。修订replay.py从真实55.wire的move schema推导此能力，另存replay-with-frame.json：程序最终输出完全一致，30条回执仅world_delta_m类型说明改变。原55.wire/response、22.npz与截至55轮preflight原ledger前缀已补交。源包tar -d通过，不重跑模型或物理，也未改在跑源码；两种描述均不证明中心对应目标。
