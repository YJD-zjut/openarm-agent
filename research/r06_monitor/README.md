# R06 Monitor 研发记录

## M01 能力分层审计

提交：`c2a06cdae7bec503423890538456b84a07b4845f`。

`simulation/rua_r06m/capability_layers.py` 提供只读的五层能力对账：
`physical_potential`、`implemented`、`authorized`、`exposed`、`used`。
每层必须有独立证据来源，缺失证据保持 `unknown`。工具存在、规划器候选或身体潜力不会被自动当作 Agent 实际使用。只有当正负证据声明了相同的能力范围时才报告矛盾。范围不同或未声明时标记为未关联，避免把另一个运行或本体配置误当作反例。

验证：`PYTHONPATH=simulation python3 -m unittest -v simulation.rua_r06m.test_capability_layers`，7 tests passed。CLI 自控和 JSON 输出也已通过。

适用范围：离线证据整理、Self/World 与能力审查。它没有授予权限、选择目标、规划动作或修改生产入口，不能代替真实执行、物理效果或自主使用证据。

当前限制：尚未接入 E04 原始记录，也没有证明任何新能力已经被 Agent 使用。E04 仍由独立用户服务托管，终态文件尚未出现，禁止据旧日志启动 E05 或重放请求。
