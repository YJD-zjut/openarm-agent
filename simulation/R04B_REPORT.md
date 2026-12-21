# R04-B [Scientist][HC] · B-S01/02、B-I01、B-I00
2026-12-21 UTC+8，科学家台式隔离执行、自查，监工独立 RA61–62 已合入 947fd486，新增证据待独核。起点 3d800b11，历史 57194c42 不改。工单 99a00905 §11。

## Q13，先核系统
命令在 simulation 下，使用原 benchmark Python。python r04b_trace.py runs/g2-jobs/R04Aservice01/log 提取原服务日志末109个请求的预算及结束行，附全日志哈希，对应 r04b_checks/service.json。python r04b_trace.py 复算。依据单槽顺序与逐项输入、缓存、输出三元组全等对齐，无服务端全局请求ID，不由缓存量推断模型阅读。监工独立脚本用 R04_OUTPUT 指定新目录，python -m rua_r04a.signal_review ROOT 及 report_review，ROOT 下链接 r03c_data 和 r04a_checks/camera151.json；两者本地复算完成。

- r03g_open → r04a_pair.Workspace → r03g2.Session → r01_a11.trial。实际所有轮都有 recall，任务原文保留。58/51 轮各有38/35轮采用投影，原历史非全部直见。r03_context.shrink 保留末轮和最近双图；r03d_context.retain保留去重表面，r03f_history_effect.keep 保留执行边界；旧细节可按索引回取。末轮14/11个实际动作边界均可见，S152共16条查询，去重后15条直见。末两次同像素不提供两份独立证据。历史图、当前图及非双图的实际覆盖见逐轮表。原系统没有继承 r03f_continue.Defined 的术语说明。历史 gap、物体表面 z 和手位置同时存在，不根据数值相似认定来源。
- panda11 gripper_qpos → bridge11.gap 的极差是关节位置跨度，不保证是指垫表面净距。r01_a11_guard.Track 在首次许可闭合接触后跟踪同体，empty 反映跟踪器，非语义分类。supported 取跟踪体桌面链接，非完整承重；opposed_recent 要求两侧接触和上次连续对夹相对位移不超过原8mm。释放终点无指接触重置。r04b_trace 独立从指触、桌面链接及相对位姿复算 S151/152/145 的5240/4212/3585个采样并对照终点、回执与送达值，覆盖空闭、支撑、离桌、释放。限已查正常记录，未证明传感完备。物体净空、提离与身体位置分开，前两者仅离线评价。
- 实际 live.json 32768单槽。Basalt 本地 serve/prompt.py CTX_SLACK=8，service.py _fit 要求输入+输出+8≤窗口；旧 fit 遗漏8，在本对未触发。r01_a11 4096输出偏好叠加 answer_room=auto 预留1024，扣除16收尾后预算3056。S151/152 分别20/18次真实服务强制收尾，与 usage 中3072逐项对应；S152最后18次中17次命中，末答 stop，不是完整响应 length 截断。最大请求跨度38.94/42.48s，未见75秒 socket 超时或累计预算终止。未证实推理收尾导致误答。旧成绩、保护和监督资格不变。

## R04B201 预登记，2026-12-21
固定两组末次请求做2×2，复用原图、Qwen4 low、原任务、全部工具及温度。原文/复用原术语表补充量测定义，4096/原服务实际剩余输出容量，顺序见 r04b_read.ORDER。每格一次，原版复演检验再现性。记录是否继续请求工具、终报提离和方向、实际依据、未知和成本；工具意图不派发，未终答不算答错。无正确身份或任务答案注入。无动作、无训练、不推断自主收益。实际命令 bash r03g2_job.sh R04B201 r04b_read.py R04B201。离线允许完整等待单次本地响应，不自动重试。
