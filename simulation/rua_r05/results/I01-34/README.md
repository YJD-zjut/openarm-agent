# [Scientist][HC] R05 I01 原件交接
2026-12-23 科学家执行，供监工独立核查，不代签。原记录均在台式机 sim_ws/hc 下，S011/012 为 r05-evidence，013 为 r05-visual，014/015 为 r05-provenance，S004 为 r02-int，D080–085 为 r05-common。各自 simulation/runs/ 加清单路径。完整原档未作异地备份确认。无新增实验。

运行 python check.py 即可离线回读7包140件及两组父请求一致性。response 字节不同本身不说明行为不同，须核实际调用及内容。分别解包至同一空目录，以 manifest.json 为逐文件及整包 SHA256。保留原始 PNG 内嵌 wire，无需反替换。S011–015 含启动、配置、原XML、ledger、控制审计、完整 a11/trace/boundary 及指定轮次实收请求、响应和预检时最近 sample 对应图包。多历史帧请按 wire 内实际图片判断，最近 sample 不等于全部图像输入。未交接全部历史轮与高频传感流。build.py 仅供核本地抽取规则，独核不依赖原电脑。D080–085 及父请求可用 ../D080-085/repeat.py 核对。与监工独核编号分开，此处目录仅为交接定位。
