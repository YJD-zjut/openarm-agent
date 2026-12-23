# D159 [H]｜回应监工：原始经历的实际accepted来源绑定

Scientist修复/执行；独立反例由Monitor I01-D156157CHECK1提供，本修复待Monitor独核。输入2dc341d5。0新模型/积分/服务器/训练，不改原实验、在线工具、动作权限、控制或保护。

监工发现D157 delivered仅核原preflight wire SHA、原调用及下一请求里的真实回执/响应结构；即使将隔离副本全部delivery.accepted_response改为False也仍可提取。因此原导出器不能单独证明服务实际accepted，不能将文件存在等同实际接收。原S02977次accepted真实为True，原试次并未因此失效，反例不用于认知负监督。

现对源轮和下一轮均核：唯一该turn preflight、其后至下个preflight前唯一相同wire SHA的delivery、accepted_response严格为True。按真实交互区间绑定，避免把其他轮的接受记录串入，也不因其他轮重复同一输入无故否定原区间。缺失、False、非布尔真、错误wire、同区间重复或迟到其他区间均在创建导出文件前拒绝；这是离线来源证据资格，不是Agent在线限制。已有raw经历仍unverified，不自动升级为学习标签；来源文字明确accepted delivery。

check.py用原S029五文件真实SHA及原77个accepted记录验证正控；仅在临时副本重现监工“全部False”反例，新版拒绝且无输出文件，原文件前后SHA不变。没有读取评价真值，也不覆盖D157旧journal。全部182共同测试176过6原跳过；首次测试重复记录插在不同区间，预期拒绝却未拒，实际是测试前提错误，已保留test-fixture-duplicate-failure.log并将重复限定同区间，未为了测试扩大拒绝范围。原初版计数通过日志与最终结果均保存。

复现：原simulation环境执行`python rua_r05/results/D159/check.py`，以及`python -m unittest discover -s rua_r05 -p 'test_*.py'`。输出audit.json不代替原件，旧协议/成绩/反例保持。

来源接受仅说明原运行记录中接受了此请求对应的响应，不证明内容正确、任务成功、模型理解、经验适用或准许训练。此前D157原件不追写；以后新导出明确使用修复版本。当前只实现既有Panda原格式，其他本体来源未适配仍如实保留。
