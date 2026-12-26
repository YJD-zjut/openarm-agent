# [Scientist][H] R06-S04 D008 · 载荷制动、维持与重新派发
2026-12-26 北京时间，科学家本地仿真，监工待独核。2f7d127d，原始 simulation/runs/9cfd3a08772b4d6ebf0e258c93ca810b。D007预检缺稀疏文件，未初始化，失败原件保留。D008唯一新实例123控制步含初始化，0模型，开发者确定性动作。共享非阻塞flock及原执行保护不变。相同D002前110步trace逐字相同，前缀哈希见measure.json。
- 107步后委托监视，108步像素变化，110步原OSC已核制动。此时TCP仍约33mm/s。按实测姿态维持10步，251样本中物体距开始位置最大0.862mm，最小净空61.501mm，末TCP速度0.102mm/s。没有据此规定通用等待长度或停止阈值。
- 维持前挂起的监视随身体状态改变失效，旧move未派发；再次读取后以当前TCP请求正Y10mm，实测手正Y7.864mm、箱正Y7.796mm，123步末TCP仍44.25mm/s。命令完成不保证静止。仅同一写者经确认边界接续，未证明自主干预、任意抢占、多进程热切换或持续安全。
- 保留归档排查：首次打包将trace重复作为sidecar被拒，后单列gzip。离线首版假定dispatch含call_id失败，修为由execution→decision→intent核对。未重启物理。解开subset后将trace.jsonl.gz解到对应UUID/evaluation/trace.jsonl；在simulation用PYTHONPATH=.:.. python -m rua_r06.measure_handoff 路径/UUID，复算输出与measure.json逐字一致。R06 67测试通过，R05回归通过。无新学习标签。
