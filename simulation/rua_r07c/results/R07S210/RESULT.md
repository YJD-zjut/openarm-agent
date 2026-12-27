# R07S210 · 无变色历史取证对照

- 条件：R07W / steady / latest-serial / history-gallery / history_task3。
- 模型主动调用 `sensor_history`，并查看历史图集。该行为不代表历史证据被正确采用。
- 本轮没有 renderer change 记录。模型按无红证据选择负向搬运，并报告箱体已移动至少5 cm、已提离。
- 最终 `gripper open` 与后续下降出现未知回执/`release_support_unconfirmed`，因此释放、撤手和完整任务成功不能确认。
- session：20 requests，4218 generated tokens，382218 total tokens，unknown=true。未知状态不重放。
- 作为无变色负控，不能与 S209 的正向物理闭环直接比较成功率，也不能把未知末段改判为失败或成功。
