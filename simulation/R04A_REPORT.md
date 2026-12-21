# [Scientist][H/HC] R04-A 定向研发记录

科学家实现和本机验证，监工独立研发与复核尚未由科学家代签。工单管理5e4f9fdb的R04 §9，共同起点8d75532。实际认领时间见原工作单。旧R04结果、控制器、接触与载荷保护、严格评价冻结。

## A-S01：派发前反馈与原生解码

真实来源是A09第32轮、A10第19轮、A13第48/49轮原请求响应，按原清单核哈希后提取原工具定义和原始文本至r04a_fixture.json（不含重复图像）。r04a_arguments_test沿固定07111e1解析源码及**实际终批thinking.parse/parse_answer入口**复现，不把旧stop-at-tool入口混作终批服务。最初测试用错入口导致turn boundary mismatch，另有合成Policy漏profile/writes，均为测试编排错误，修正后14项通过；保留arguments-initial.log，不能解释为模型能力退化。

最小修复：

- 原生层只在显式RUA_ARGUMENT_FEEDBACK=1时允许把已知工具的额外/缺失参数保留到Harness审核；复用原单调用解析器和已有思考/回合边界，不执行代码、不补语义参数、不忽略额外字段。未知工具、重复字段、错误JSON、角色跨越和原A13末轮坏格式仍拒绝。终批服务原来允许多个独立工具块，此行为不由本次改写。
- 新R04-A策略显式混入ArgumentFeedback，按原严格SCHEMA用成熟jsonschema校验，位于experiment.call之前。原生发现格式需要flat投影，条件约束仍由同源严格Schema审核；不是声称原生模板支持allOf。after_operation按真实已返回操作数声明必要性，并返回缺项/当前操作号，不替模型填入。check_motion只声明底层一直支持的move_relative，不新增夹爪试算能力。
- 仅确知未进入处理器的拒绝返回not_started/dispatched=false。进入处理器后抛出的异常（包括伪装成NotStarted的异常）仍保留unknown，停止该试次、不重发。旧策略未启用新Mixin时保留原行为，历史unknown不重解释成可重试授权。
- S84子动作已执行后父read/partial/unknown的原回执读取与组合反馈回归保留，本次不再造第二套执行账。

复用：原生解析器、boolean正规化、thinking解析、原body schema、jsonschema的Draft202012Validator、原study循环及Guard/Bound。没有改变硬件robot_actions实现、模型权重、生成预算或接触许可；新增都是本地仿真/部署候选，正式采纳与独立复核另记。

```bash
# 既有仿真环境和PYTHONPATH；零积分、零模型
python -m unittest r04a_arguments_test r04_archive_test r04_workspace_test
# 监工在独立新服务进程显式启用解码反馈候选，不改旧冻结服务：
export RUA_ARGUMENT_FEEDBACK=1
# 复用原服务启动命令和原端口管理；新自主入口，示例参数非执行记录：
python r04a_open.py NEW_ID E05 hold constant EXISTING_PORT
```

不能把合成循环里handler被调用当作机器人运动或自主纠错证据。14项仅证原文回归、动态参数契约、两次新授权的合成后继、真正unknown隔离及S84旧反馈回归。尚需实际身体见证与新自主任务。

## A-S01-W01 物理见证预登记

新ID R04A-S01-W01，模型0，单独托管、单写锁、原MuJoCo3.6.0（已有wheel解包）和现有E05/seed31。机械正控使用A14的胸部index1及原首个合法预览，不代表模型选择，也不引入正式Agent真值。

序列：真实双图→缺concrete_blockers的闭爪请求（要求qpos/ctrl/time/ops完全不变）→原合法复合抓持→缺after_operation的带载运动请求（同样要求零派发）→开发者单独提交携带真实当前操作号的新请求，Base负X移动5mm→真实双图。保留原保护、跟踪和严格hold评分。拒绝后实际闭合/抬升/运动由原执行记录及物理轨迹核验，不用程序返回名代替。该限定序列只用于机械/接口见证，不作为自主恢复经验或训练标签。

发生异常/保护/未知立即记录终态，不自动重试，不修改旧分或放宽保护。完整原档仍在既有runs和r04a-jobs；Git保留摘要、原始调用回执与清单。候选命令和退出码在作业start/end记录，实际结果另追加。
