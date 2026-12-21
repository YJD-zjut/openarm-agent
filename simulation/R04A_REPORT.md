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

### W01 实际结果

固定c38bbb7，实际进程188729、独立用户服务evorua-R04A-S01-W01，正常退出；日志r04a_checks/w01-journal.log。原run e944488e33e84bd0a37377fa00b48394，原MuJoCo3.6.0已有包按独立PYTHONPATH加载，未改既有环境。墙钟9.331s，模型0、训练0、服务器0。受保护真实物理时间0.450→9.275s；两份实际运动回执均completed。

两项缺参各返回not_started；前后time/qpos/ctrl/ops摘要逐值不变，未分配操作号。中间原复合抓取实际闭合并抬升，独立最大提离81.3996mm。另行提交含正确after_operation=1的新带载请求后，实际Base位移[-5.09495,-0.04861,-0.21149]mm，原目标跟踪残差0.23687mm/0.00088637rad。末100个10ms物理样本均双侧接触且离台，原严格hold评价true，wrong_lift=false，非目标位移0.582mm、原disturbed=false。

该结果证明本候选的预派发缺参没有消耗物理机会或操作编号，后继合法授权确实可产生受保护的身体效果；不是模型自行改正参数、不是独立全程自主任务，也不证明一般恢复收益。原A09/A13unknown与失败成绩不变。旧65项共同回归加新原文/循环/旧S84共73项通过，实际日志r04a_checks/shared-regression.log。新增14项局部集合与共同73有重叠，不相加报87项。

最小原件见r04a_data/R04A-S01-W01。完整原档41文件14275739字节由科学家台式保管，Git纳入1051962字节，全部条目大小/SHA256及包含范围在manifest.json；完整异机备份尚未独立核验。Git包保留原physics.npz、contacts/config/layout/operations/stages、实际双相机PNG与body及完整调用回执，支持独立重算原hold评分；未复制原始深度与高频solve，不冒称完整受力机理复核。

A-S01当前为候选实现和机械见证完成、待监工独核及新自主任务；A-S02/03/04/05与A-I00仍继续，不因本子项交付关闭R04-A。

复算入口（simulation 目录，沿原 PYTHONPATH）：`python r04a_archive.py --verify r04a_data/R04A-S01-W01`。先核纳入的32项大小与SHA256，再在临时目录按原版重评并逐字段比较，复制件 operations.json 追加空白应在评分前拒绝。科学家自验，非监工对 W01 签署。监工已在工单限定复核 c38bbb7；同轮模型预先写出多个操作号即使顺序通过，也不能计入使用了本轮中间反馈的自主纠错。

### A-S04/05 Panda 自主配对预登记 [HC]

科学家设计/执行。R04S101–104 顺序为新布局 C 蓝立方体可选程序、C 直接、D 黄长方体直接、D 可选程序。各自新会话，无固定动作、答案、提示编程或强制途径。位置、朝向明列于 r03e_boxes.FRESH，沿用两种已有几何，非新物体泛化。两条件之间仅裁除 Workspace 工具的呈现及权限，保留同一运动、预览、委托、历史回执和保护。核查匹配首帧及实际使用，注意工具表变化也影响输入分布，未调用不归为程序执行。

沿用 Qwen4 本地 Basalt 32768 窗口、原分段及主机保护、无累计任务步数/轮次上限。每个编号单独托管，未知停查，不重发。记录原始请求、回执、物理接触及成本。沿用 r04_hold_score，核实际双侧夹持、提离超过30mm及末段连续时间，独立列出终答和程序子执行。无运动单列，缺测不补分。启动 bash r03g2_job.sh R04S101 r03g_open.py R04S101，其余顺序替换编号。35项本地配对与旧回归通过。此处为自主持物与程序机会的初步对照，不代替目标变化、搬放或实时干预测试。
