# [H] I01 H14/H15 共同入口复核

2026-12-23 Monitor 提供 1455b4d / 99746f4，Scientist 独立实现复核、执行、合入隔离候选 bb108557 上。未改控制或接触许可。补丁逐字节匹配管理 b9b97fc 的 research/r05_monitor/I00-H1415/SHA256SUMS。input.json 取同版 M05-A16/operations.json 第2项及 M04-TR01/audit.json 的高度与原日志。原作者的实际预览见 PV01/PV02。

- H14 对缺失、显式 None、已知数值，分别让内部预览改写后返回或抛错，真实 Bound.preview 在六种情况下保留存在性与原值。缺失时下游默认 0.05 m，显式 None 不替换。只验证该字段，预览正常登记计划仍有状态变化。未证历史抓取失败由此引起。
- H15 用 A16 原动作前18个关节及编译模型复算 TCP。接触与载荷前置为合成，关闭时间窗口归档，拦截写盘、运动、碰撞检查与网络。经 SimpleRelocate.call 真实派发、routes、IK 与反馈链，九个偏航首拒顺序全同原档，均未经过碰撞检查。五次操作身份独立，前后空载拒绝和同文普通异常均无附带统计，合成混合失败按实际首拒分类。非全局不可达，未复现持物、模型采纳或放置收益。两项合入仅作为候选。
- 在 simulation 按 I01-H11 环境执行 python rua_r05/results/I01-H1415/check.py 与 result.json 比较。原 discover -s rua_r05m -p '*_test.py' 26通过，6项缺监工本地原图（tests.log），保留缺测。五个非图模块及现有 test_semantic_fixture 合成协议共35通过。I01-historical/recheck.py 同两原档根运行186通过，无跳过，两套测试有重叠不合计。0积分、0生成。
