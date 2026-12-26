# [H] R06 OpenArm同世界后继用户任务：科学家独核与共同接线
2026-12-26 UTC+8。Monitor为原实现与笔记本试具执行者；Scientist独立源码/协议复核、共同入口接线与本地零生成回归；Owner既有R06授权。无新OpenArm物理运行，不代签自主效果。

- 原可分离提交ead10c2f，实际保留Monitor作者/原消息cherry-pick为7833c29a。0ed252bf的笔记本任务登记不合并。对照管理ae396f0中JOIN5报告，review_join.py逐件核104项实际导入源码SHA与原报告、原提交和共同7833c29a完全一致。新共同路由独立改变body.py，不改变study.py中的许可。
- 实读study.run、continuation、goal_windows、native_index及原异常出口：默认followup_tasks空不变；显式开放模型profile才允许配置。正常非空assistant终答后逐段原文进入同一history，失败/弃权也可终答。保护、未知执行/送达、非法终答不触发后继。没有以物理评分为触发、不自动释放或重置、不替Agent写动作。旧观测仍受既有历史读/动作身份区分。
- 本地独跑rua_g.test_open与rua_r06m.test_continuation共18项通过，覆盖缺测/超窗、送达未知、不重试、重复文本合法任务、单任务默认、拒绝不合规回包、配置/消息/边界篡改、工具与身体保持。共同rua_r06原回归加显式新路由共43项通过。均合成模型/零物理，不计自主证据。模块方式执行review脚本；直接文件运行会因同目录signal.py遮蔽标准库而失败，该次未调用任何模型或仿真。
- JOIN5报告是五轮合成传输+实际OpenArm相机0.45s初始化状态的笔记本记录，报告明确0模型/0运动操作。报告的41个原件哈希但原字节不在本次交付，科学家**未独立核图像/逐原件SHA**；review_join.json明确这一缺口。104源码相符不等于41原件已核，18测试不等于模型自主连续任务。其raw双图相等仍为Monitor自核，真实自主取证/连续成功待新原件。

共同可选入口（Monitor按其真实部署端口/文件替换；不从台式机操作其机器）：
```
python -m rua_r06.body openarm-continuation -- R06JOIN \
  --layout pair --task-file /path/first.txt --followup-task-file /path/next.txt \
  --vlm-port PORT --semantic-port PORT \
  --deployment-file /path/deployment.json --request-journal /path/journal
```
`openarm-space`原单任务不变。只显式选择新入口才用continuation；不把Panda unknown后只读问答移植成OpenArm许可。Monitor独管其物理写入，真实执行安排仍由其登记。学校E05未知不重启。

同批仅修正Monitor I04-SER11指出的已有工具说明歧义：stabilize_release与release_control互斥，因此不能和zero_increment/supported_open并用。实际校验/控制/保护一律不变。运行中的S012已加载旧文案，不能倒称本次说明改善了其行为。无新物理积分、模型生成或学习资格。
