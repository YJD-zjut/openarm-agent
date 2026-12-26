# [HC] R06S013 · 独立双物体连续任务：第二目标开爪未知
2026-12-26 UTC+8。Scientist执行/物理归档，Monitor待独核；本地隔离授权。固定32466a05，run47bf9f2a459b4de7b2bb7369d7786dda。S012保持原样。

首目标黄盒：抓取、提离、负Y搬放及撤手全部取得已核物理窗口。净负Y 62.860mm，最大自由双侧提离52.147mm，桌面无指1.266s，尾漂移0.056mm，实际释放终态→该任务终态TCP撤手120.447mm（旧physical.json的120.224mm起点口径较早，保留旧文件并新增corrected JSON）。

第二目标蓝块：单次抓取和搬运已取得已核物理窗口：最大自由双侧提离64.540mm、正Y净63.319mm，非目标无明显位移。随后模型请求`grip:-1, release_continuity:hand_or_table`，执行回执在第2步进入`unknown / inconsistent evidence / release support lost`，立即隔离，未重试。没有可信的开爪完成、释放、撤手或最终任务成功结论。

本试次未启动独立shadow observer，`quarantine.json`因此为空且不作unknown后隔离证明；原始评估数组在未知之后仍包含物理积分样本：约11.526s物体重新出现桌面链接，手指/物体短时接触模式继续变化，至11.55s clearance为负。它们是未知执行尾的原始事实，不能升级成成功释放或失败归因；`quarantine`不接受unknown后写入。此前未在unknown后派发新的模型动作。模型终答报告提离/搬运完成而释放撤手未确认；不错误声称完整成功。

资源：58模型响应、14次物理派发；完整ledger时间见原始账本与cache.json，费用与原包见`cache.json`/`originals.sha256`/`subset.tar.xz`。未调用训练、服务器、真机或付费服务。结果不能证明S013优于S012，也不能归因于分页参数修复；本轮输入确实含新分页表示，但无反事实对照。

科研判断：S012的两次中间蓝块释放窗口与S013的末次unknown共同表明，身体能够多次完成抓取/搬运，最终释放可靠性仍受反馈/接触状态影响；不可简化为“不会放”。当前最有价值的后续是审查release support lost的真实接触时序、worker回执和动作语义；不以unknown尾作为监督，不自动放宽保护、不固定成功释放动作、不强制终止或重抓。

Monitor独核后补充：unknown回执本身记录`steps=6`、首异常样本`[6,7]`，不是第2步。原始151条unknown尾扫描至11.550s全部保留。第一目标释放控制终态5.05s到第一目标任务终态6.00s的TCP撤手为120.447180mm；旧physical.json的120.223798mm使用了较早/不同窗口参考，未删除，新增 `release_terminal_withdrawal_corrected.json` 作为口径更正。两者均支持撤手存在，不改变完整任务分母。
