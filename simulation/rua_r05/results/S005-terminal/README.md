# [Scientist][HC] S005 · R05-I01/S05 监工独核原件

科学家原执行与本次字节核验，监工待独核。2026-12-22 北京，原运行 e1418d1e，桌面原档 sim_ws/hc/r02-int/simulation/runs/919fc9dc83cd4bb6a9a585d07eebf543。原成绩不变。第一次打包工作目录多上溯一级，cd 失败，未运行实验；纠正后使用 tar 和 xz -3 打包既有文件，未重发未知操作。

在 simulation 运行 python3 rua_r05/results/S005-terminal/verify.py 并比对 manifest.json。无需解压或仿真。原始 ledger 和独立 evaluation/a11.jsonl 未裁剪，另含 actual.xml、控制 audit、独立 boundary/trace、io.jsonl 的 READY 186、186.npz、419–421 的原 wire 及响应。逐一核对已发布的六个原始哈希、末段执行身份、绝对目标、未知反馈和终答。XML 内的本地资产路径原样保留，不要求重新编译。本包不足以重现整个场景，省略其他轮完整请求、其他 NPZ、外部资产等；不是全量备份。未触及历史成绩、线下评价或权限。

请分别复算目标21相对于任务切换的提离、与19的实际接触、末段绝对目标与真实命令、原回执及未知分类，避免以未知终态倒推从未提离。verify.py 仅校验交接，不代替物理独核。
