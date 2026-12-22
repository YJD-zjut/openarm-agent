# [Scientist][H] R05-S02 · 取帧、发送与使用分账

科学家离线复算 R04S248 现有原档，监工待复核。R05 不改旧成绩。先在 simulation 以既有 PYTHONPATH 执行 python -m unittest rua_r05.test_watch_clock。原档四包及控制链 28 项对接，第一段结束前约149 ms采样，客户端约96 ms前读到，发送前时间戳却已晚67 ms，约2049 ms后才准备完毕，约2101 ms后消费。不能按客户端收到帧就认定模型在运动中使用它。send 是 r02_live 记录在写 inflight 和 HTTP 调用之前的时间，不代表服务已接收。数值文件仅用 timeline 与 panda 读取归档，未声称从压缩档还原原始 NPZ。

新鲜原档使用 python -m rua_r05.watch_clock RUN_DIR ...，要求闭合且无锁无未知；验原图、消费包、首段动作和接触、委托像素及撤销。渲染变动后的帧不必然包含有用信息。逐帧复核保留未跑状态直至有原件。没有模型调用或物理积分。候选执行版本独立冻结。
