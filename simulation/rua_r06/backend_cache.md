# [H] 本地 Basalt 缓存计数来源审计
Scientist，2026-12-26，只读本机实际部署源码及原响应，无新推理。服务runtime/basalt LICENSE为MIT，Copyright 2026 Jesús Gulfo。本报告未复制实现，不修改部署服务。

`serve/engine/process.py` DONE解析将第9字段读为reused；`serve/service.py` request_timings用reused生成cache_n，并以prompt_tokens-cache_n生成prompt_n。313项原请求同时与preflight、response及charge一致。该链说明计数的实际来源，不是由EvoRUA自行估计节省量。没有引擎时钟时函数返回None，不能补造时间。

`serve/router.py` join对池服务session用blake2b(16字节)形成路由键；副本选择还比较prompt前缀（32字符起、截取4096字符保留）。这是副本亲和路由，不等于底层KV缓存键或跨图像可复用性证明。单实例当前实收prompt缓存量可测，但不能拿该router键当完整模型状态等价关系。底层engine/bin实现及实际驻留字节未核，S11仍部分完成。

本次核源码SHA256：
- router.py `126e395bbff88996e5788daa878cad4b7dd6df339764fb91be61802c35e971d0`
- service.py `46aba2f18101219ded8157170b0ce3b975b7f88b3286598754f8cf7534d0f689`
- engine/process.py `9fae385f438ae8b36ed56bc44c85f24079eafdc54c68f796d74abb375d8274b7`

路径在科学家台式机 `/home/yjd/openarm_agent/openarm-rua-local/runtime/basalt/serve`。这是本地已部署快照摘要，不声称上游固定commit或完整可重建发布版本。原模型服务/二进制/权重未加入本代码仓库。后续服务升级以摘要复核该计数契约，不能未经核实迁移到Transformers或4B后端。
