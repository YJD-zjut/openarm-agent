# D158 [H]｜隔离后保留已有任务资产与原始经验的只读机会

Scientist开发/本机核验，Monitor独立复核待办。输入7af15661。无新物理积分、模型生成、服务器、训练或真机操作，不改S029原成绩及unknown。

## 已证限制与最小修复

workspace.Session.model_tools在diagnostic下直接返回，actor也将所有资产/经验工具送回继承隔离处理，因而read_asset和query_memory两个纯读取工具均不可用。写入保护不需要剥夺这些既有档案读取；它们只访问已有JSONL和session.saved，不调用身体、相机、规划、模型或执行器。

现在隔离后仍提供read_asset；已显式配置memory_path时提供query_memory。只对这两个工具绕过原diagnostic返回，不开放save_asset、remember_experience、workspace或运动，不清readonly/unknown/快照，不推广经验为知识/许可。无记忆配置不默认创建或注入记忆。读取不存在资产或未配置记忆仍明确not_started且dispatched=False；保持duplicate-call校验。Assets构造不创建文件，实际读取未写原journal。

首次整套回归暴露另一个已有假设：archive提示与r03g2_context.directory用“工具集合恰好等于past_view/last_receipt”识别历史只读模式，增加合法只读工具后反而重新宣传并不存在的recall。修复只影响生成的提示：archive明确枚举现有只读工具子集；directory仅在实际工具表包含recall时宣传它。原工具/历史消息/索引不改，无新增限制。原第一次失败及中间失败日志保留，不为通过删除测试。

## 验证

- 181项共同测试175通过6原跳过，另53项指定历史R04测试全部通过（mj_step被禁止）。旧缺件已按I01-legacy-fixtures原Git恢复，不重跑历史物理。
- check.py核原S029终态locked/unknown与原77.wire实际工具列表，复制D157已核来源的原始经验到临时独立journal，经当前真实隔离actor查询，返回同一unverified条目及applicability=not established；资产目录可查、原文件逐字节不变、空目录读取不创建文件。原ledger/原D157journal前后不变，socket.connect禁止。audit.json含原SHA/工具及结果。
- 正负控覆盖原工具保留、无新运动/程序/写入、配置缺失、未知条件、重复call、错误参数及读取后unknown/readonly/snapshot不变。合成状态仅验接口；不冒称原S029模型已经使用新增工具。

## 边界与复现

原benchmark Python/原PYTHONPATH，在simulation执行`python rua_r05/results/D158/check.py`及`python -m unittest discover -s rua_r05 -p 'test_*.py'`。旧回归用I01-legacy-fixtures/regress.py。

本项恢复合法认知机会，不代表经验内容正确、学会纠错、实际模型采用或任务收益。用户自主决定是否查询和如何使用，不自动安排检索，不把未知恢复为可运动，不将保护放宽换取成绩。继承旧实验冻结，新代码仅后续新ID使用。
