# [H] R05旧能力回归：恢复原Git证据依赖

Scientist本机执行/核查，Monitor独核待办。输入共同9c2950d4，不改代码、测试、旧评分或原实验。不是新任务试次，不以此宣称原113测试已完整重验。

H11批次的16模块回归53项报告17个错误，均为原件缺失。继续核Git tree及当前sparse-checkout发现：原件仍在当前固定提交，工作树明确排除了r03c_data等目录，不能把工作树缺件误写成Git原档丢失。

restore.py只从固定9c2950d4现有Git对象恢复这些测试实际需要的16条原归档、兄弟摘要、原去重图像以及一条R02 tap。对已存在文件逐字节检查，差异则拒覆盖；不修改稀疏检出配置，不下载或重新运行历史实验。最终1161原文件118349725字节，来源/逐SHA见complete-manifest.json，不在Git再次复制这118MB已有原件。

依赖恢复分三批：第一批原目录恢复后报告10个错误，去重图像/兄弟摘要尚缺；第二批补图后5个错误，额外R04S31及其他兄弟摘要尚缺；最终完整依赖闭合后53项全部通过、无跳过。recovered.log、recovered-with-images.log、final.log保留所有中间结果，未改测试为跳过。regress.py另在mj_step禁止下运行相同16模块，结果见zero-integration.log。部分测试用显式合成Sim推进伪时间，不是物理积分；原模板计数测试为分词/渲染非模型生成。

复现：simulation下`python rua_r05/results/I01-legacy-fixtures/restore.py`，使用原benchmark Python及原PYTHONPATH执行`python rua_r05/results/I01-legacy-fixtures/regress.py`。恢复来自已有Git对象，无需监工新传输、服务器或模型重跑。

本次结论是指定旧调用链/原档回放53项兼容，不是完整113项复跑、全部历史物理复现或新自主行为收益。原113完整命令/覆盖仍未重建；旧冻结日志不变。相关缺件在此适用范围解决，其他未到场原件不推断存在或丢失。
