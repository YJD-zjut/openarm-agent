# [H] 本地 Basalt 缓存计数来源审计
Scientist，2026-12-26，只读本机实际部署源码及原响应，无新推理。服务runtime/basalt LICENSE为MIT，Copyright 2026 Jesús Gulfo。本报告未复制实现，不修改部署服务。

`serve/engine/process.py` DONE解析将第9字段读为reused；`serve/service.py` request_timings用reused生成cache_n，并以prompt_tokens-cache_n生成prompt_n。313项原请求同时与preflight、response及charge一致。该链说明计数的实际来源，不是由EvoRUA自行估计节省量。没有引擎时钟时函数返回None，不能补造时间。

`serve/router.py` join对池服务session用blake2b(16字节)形成路由键；副本选择还比较prompt前缀（32字符起、截取4096字符保留）。这是副本亲和路由，不等于底层KV缓存键或跨图像可复用性证明。单实例当前实收prompt缓存量可测，但不能拿该router键当完整模型状态等价关系。底层engine/bin实现及实际驻留字节未核，S11仍部分完成。

本次核源码SHA256：
- router.py `126e395bbff88996e5788daa878cad4b7dd6df339764fb91be61802c35e971d0`
- service.py `46aba2f18101219ded8157170b0ce3b975b7f88b3286598754f8cf7534d0f689`
- engine/process.py `9fae385f438ae8b36ed56bc44c85f24079eafdc54c68f796d74abb375d8274b7`

路径在科学家台式机 `/home/yjd/openarm_agent/openarm-rua-local/runtime/basalt/serve`。这是本地已部署快照摘要，不声称上游固定commit或完整可重建发布版本。原模型服务/二进制/权重未加入本代码仓库。后续服务升级以摘要复核该计数契约，不能未经核实迁移到Transformers或4B后端。

## 2026-12-26 被动事实补证（无新模型调用）
`backend_state.py`只读当前/metrics并白名单保存，无提示词/请求历史/凭据。实际引擎自报commit fc721dec25、KV int8、slot_cache=1、media_cache=1；这是服务事实，未独核对应C++全源码。两次S012期间/结束后的快照在其原包中，完整服务回包不归档（仅摘要与SHA，不能据摘要重核未归档字段）。引擎CONV行通过conversation_facts→service.metrics保留parked/bytes/restored计数；首份读到1份park、547909240 bytes。它是最近引擎报告的RAM会话park量，不是GPU活跃KV驻留，也不把kv_room容量343932928bytes或kv_resident=0直接解释成实际KV占用。未清cache、重启或改服务。

进一步实读engine/vision.py：Vision.normalize对普通PNG原字节直通，_encode_one用SHA256(data)前32十六进制字符作图像内容缓存名，raw_keys映射规范化内容；ENCM句柄/丢失回退与完整KV前缀仍是不同身份。对**相同像素**的两种PNG压缩，实际部署normalize保持852/82bytes各自原样，得到不同内容键88aef1d28f4d4cbebb1dad5fa0837702 / 071c5117a4989708daf032110a0d4ee5。是源码/纯预处理实验，不是实际编码命中、生成等价或加速证明。不能因为图像看起来一样就假定后端复用，也不为优化缓存改送入模型的真实视觉质量。

尚缺：引擎多模态KV精确等价键/每会话活跃驻留字节、匹配冷暖输入生成对照及端到端净收益。保留未知，不用router亲和键或总体GPU显存补造。两个零请求负/正控验证白名单不泄露含假凭据/提示词的回包、缺字段保持null、读数失败不填0/不重试。未扩大生产权限。
