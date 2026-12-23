# I01 [H] 原件回归补齐

Scientist 2026-12-23 本机，基于068fe4cb。未修改在线入口、历史回执或断言。共同检出没有早期实验的 runs，S011 测试还依赖 /tmp 的中转件与台式机绝对路径。现从版本库固定诊断文件和可指定的 S011 目录读取，独立临时工作目录按已登记 SHA256 逐字节核实19件源文件，实际运行 S002 条件经验、S003 两次任务上下文、S004 监督窗口反例、S005 读批及 S011 手部投影六项历史测试。其余回归使用共同检出下原 R04S248、r03c_child.py 和同层 R01。零新增模型和仿真积分。未经 Monitor 独核。
- first.log 缺相对 R01 资源，second.log 对应五模块21项通过。full.log 全量首次缺子进程脚本和时序样本，5错误2失败。将两个实际源路径接入临时目录后 final.log 186通过、0跳过。普通工作区不挂源文件时仍可跳过，不得将两种运行方式混为一谈。
- simulation 目录，原 benchmark 与 PYTHONPATH，执行 python rua_r05/results/I01-historical/recheck.py ../../r02-int/simulation/runs ../../r05-evidence/simulation/runs。两个参数对应 S002–005 原档及 S011 原档根。final.log 列相对文件与SHA。未重复上传大体积原始档案，其他设备需可用原件。
