# R06 [H] I00 / I02 · 本地仿真
Scientist 设计与执行，Monitor 待独核。R06S001 是独立新实例，继承 S031 完整自主基准，非新 Duplex 效益试验。以 start.sh 实际 HEAD 和 attempt 记录绑定版本；保留 r05_config 事件类型供历史审计兼容，阶段按运行号记。共同入口 python -m rua_r05，新增 openarm-placement 仅映射已有后端，由 Monitor 负责执行。

预登记 E02/E07，一次 R05W 宽布局初态，空记忆，Qwen4 Low 32768，原相机/观测、身体、可选运动中复查与工具按脚本。先交黄盒负Y，模型终答后交蓝块正Y，不复位。不给答案、坐标或动作前缀。沿用 ordered_placements 两个时窗，逐一检查双侧离桌提离超过30 mm、提离后指定方向至少50 mm、桌面支撑无手指接触及撤手、首物体最终保持与终答。分列失败、未知和成本，不用中途达标停止，不重发未知。原保护不变，模型终答、真实运行错误或资源异常结束，保留部分记录，不人为添加轮数上限。

## A18 与 R06P01 交核 [HC]
执行 Monitor，独核 Scientist。管理 4f907b2 的完整检出下，用 Python+NumPy 在 simulation 运行 `python rua_r06/a18.py /path/to/RUA-experiments/research/r05_monitor/M05-POST18 | cmp - rua_r06/a18.json`（正常断言模式）。独立读取压缩原件、清单与 B01A/G、P01 原输出，不重发请求或积分。

- A18 自主 d46bcd5e92ad4968915df00e522ba546，交付86/98文件逐项验哈希，缺10深度及solve/sweep两日志。23轮请求前缀、回复、22次工具回执、调用号及用量对账。538368 Token，742.38秒。check_placement 23次在请求可用而未调用，不能推断模型理解了工具。双侧离桌252采样，最大升幅81.3655 mm（0.41 s参考），末段仍夹，净水平位移3.2631 mm，未搬放。8.876 s 终答，最后物理采样8.87 s，之后120样本不算自主。无接触力或终答时刻精确插值主张。
- 操作2和3分别9次transport_ik、5次transport_ik加4次lower_blocked。期间两次身份/过期拒绝与最后释放保护单列。三次终态快照的18关节、TCP平移和时间与独立 B01A 开发者前缀完全吻合，两个逐角首拒日志与B01G原分支一致。这是状态分量与行为对照，不说明不同运行拥有相同身份或全部隐藏状态。
- P01 5ccaddbf 工具查询由开发者提供点，6行中前4拒绝，末2行是同一落点的绝对/相对表达，只算一个局部正例。两历史点的18个角度及首拒一致。新预测对指向相机壳或支架与左指，不是实际碰撞，也不曾送达A18。读过 space.py 与 verify.py，状态保护、过期拒绝和阻断积分属于监工运行见证。此处独立复算坐标、结果及日志，不声称重跑求解器或自主选点。未证明落点保持、可释放、全局可行或自主恢复。不得用于将未试动作标负。

## R06S002 [H] CAP-006 受控接续
S001 第30、32、35、38轮将 route_options 与 plan_image 合读（35含 hand_geometry），原解析器以 unsafe concurrent actions 拒绝全部9项。r03c_options.Options.actor 对已有 ref 做快照、当前状态与重解检查，plan_image_view 只读当前预览，hand_geometry 读取几何。三者均不派发身体动作。候选入口 python -m rua_r06 复用旧运行器，只改变该类只读请求的解析，逐个保留认证与真实回执。未增加读写混合、刷新或授权，无推断参数。入口注入在 S001 已完成解释器加载之后实现，未修改运行中进程，未向模型回传诊断。
S002 在全新空记忆实例复用 S001 条件、原有评价与停止规则一次。对比时同时看批次是否自然出现、参数/回执/图片是否实收、是否影响后续、实际两物体时序与成本。未出现同类批次不计为已修复的在线见证，单对不宣称稳定收益。独立观察器与实验者不参与模型决策。

## 双工基础
stream.py 复用 SensorClock、read_live 数据和单调时钟。参考 Amazon Ora 851ec44 的 [Streaming Session](https://github.com/amazon-far/Ora/blob/851ec44c128d8507c576c1036290cf78af5b2fad/ora/inference/streaming/session.py#L178)（本轮阅读文件 SHA256 d0d253c28e5addce8106d564aec562f34897c936297513e8efcc1bb927f7c9d4）待处理观测替换思路。独立实现，未复制代码或引入外部依赖。仅自动流单槽替换，已选和显式读单独保留，时间倒序拒纳自动槽，原帧可回看。S001 旁路仅核实采集、队列、运动时序，无推理/写入权限。实际消费及动态任务待验。

## Monitor E01 / STREAM1 [HC] 独核
管理 c73d4e8，Monitor 执行，Scientist 只读复算。运行 `python -m rua_r06.monitor /path/to/RUA-experiments/research/r06_monitor | cmp - rua_r06/monitor.json`。本机未复跑 OpenArm 或服务器。E01 的65个上传文件逐项核摘要，缺件见 JSON。15次实际请求与历史、回复、14项工具回执一致。相同快照下模型先查 (0.5,−0.2) 再查 (0.4,−0.1)，后者通过局部预检后由模型提交。提离83.80 mm，水平位移71.99 mm，末段只接触桌面4.10 s。分开看第一段垂直撤离40.76 mm和两段合计81.58 mm。支持本次抓搬放和改选，不证明知道失败原因、执行失败后恢复或批量查询贡献。STREAM1 按发布/接收身份与时序，3、4两包在 step 内采集并就绪。未获原NPZ，不声称重新核验像素或控制干预。M06建议按 reference + camera 分流，revision 不等于物理控制步，勿混两台机器时钟。

## I06 可追溯经验交接（2026-12-26）
experience_index.py复用R05 experience_source.delivered，把原生工具调用、下一轮实际输入、原wire/response/ledger摘要、当前目标、decision、execution及dispatch关联。对S001–006分别取得165/54/72/17/62/22条已送达工具交换，总392条，88条关联派发（包含未知，绝不表示88次成功）。0条缺后继输入只是本六例已检查调用的送达结论，不等于无丢失或行为正确。程序内子调用未被顶层模型tool_calls覆盖的，不能由该索引冒称全量认知或程序经验。自动旁路意见及无工具终答仍在原件与独立score/review中，未冒充工具回执。

所有applicability、supervision为null，未导入Agent记忆、未训练。source=researcher copied original native exchange标明研究者提取，不改写自主来源。离线索引可供监工筛选或按原件重算，不是已审核训练集。命令 python -m rua_r06.experience_index runs/<原run>，不向原目录写入。现有Memory、assets、plans与工具已提供运行侧入口，此处补交接所缺关联，不新建平行经验运行系统。

## S11真实上下文与缓存遥测
cache_audit.py从原preflight/wire/delivery/charge及后端timings逐项重算六会话，不新增推理。313项主请求均校验实收wire、cached+fresh=prompt、generation与累计费用。各组复用/未复用请求的前填充与请求时间见results/R06S00*/cache.json。不同提示长度、动作与生成量未匹配，不宣称缓存造成净加速；旁路成本另在score中，不纳入此主请求分母。真实缓存键、驻留字节及请求峰值尚未核，不因后端报cache_n便将S11整体置完成。命令 python -m rua_r06.cache_audit runs/<原run>，保持未知尾段原成绩与隔离。

I06监工反馈后的来源修正：索引新增active_goal_at_request（原preflight时刻的真实活动目标），与原goal/decision绑定分列；decision_record区分unique/not_recorded/ambiguous，未记录不生成伪decision。重算S001–007共449条交换，25项没有独立decision事件，但全部可核请求时活动目标；其余424项唯一绑定。模型工具清单、原结果及监督null不变。多候选事件不会再被字典末项静默覆盖。程序子调用覆盖仍未补齐，不能据此宣称完整决策图。
