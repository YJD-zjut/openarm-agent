# R03-E E-M01–04 开发登记

监工独立隔离实例，基线 b9240ff。EM-F01..05 各一次，固定控制 E01-hold E02-place E03-hold E04-place E05-hold。运行前以本次提交固定实现。仅开发者按可见色独选 D415 水平表面、原候选第一、原保护，无额外搜索、无模型、异常不重发。种子31/3，配置、目标索引、指令和 SHA 由 tasks.task 提供，E06 留出，勿预跑。目标与干扰物实际位置见 layout.json 与 physics.npz。按原 evaluate 单体连续100样本、50mm提离、15mm中心落区、稳定支撑释放撤离，另报错物与干扰。旧汇总仅适用于红色，不作本批评分。
复用项目 model.make/shapes09、general09.Body 与 MuJoCo 3.6.0 原生几何，视觉与碰撞同一 geom，质量55g，未变控制或接触保护。组合能力仍限桌面水平顶面、宽高、腕部重观测和唯一关联，非通用拾取。Panda 可复用 prompt 的物体及意图、几何全尺寸（圆柱为直径和高）、颜色与任务角色，须重绑自身放置区/坐标/身份和保护，不直接传 OpenArm base XY 或接触 ID。任务配置与评分仅供环境侧。

## EM-A01–04 与补充固定对照

以本次提交固定，EM-A01 E05-hold、A02 E03-place、A03 E04-hold、A04 E05-place 各一次独立会话。F06 E03-place、F07 E05-place 为固定比较，开发者按原控制，不给模型历史答案。既有 Qwen3.5-4B 851bf6e8，GPU0，greedy native21 + query_tiles，512输出、16384上下文，沿用 study 12轮开发口径。目标编号与种子按 tasks，未强制使用委托、复合或任何顺序。停止沿原保护、服务异常、终答及试次预算；不自动重发。区分终答与工具结束、T1结束和T2原window04追加1.2s控制不变观测，固定控制没有追加窗。保留真实采样与异常。单次条件只支持存在性/局部反例。

PYTHONPATH=src:integrations/codex_openarm_mcp/src:simulation，python -m rua_e.episode E05-hold。E-I00 可复用 rua_e.evidence.state(memory,snapshot_id,camera,current_state,pixel) 与 region(memory,obs,mask,current_state,surfaces)，复用已 attach 的 d26f686 观测。surfaces 仅同相机同快照可见顶面 uv/top（该观测 frame 米），Panda 无此列表时留空。current_state 传当前身体状态 ID。无对象赋权。CLIPSeg delegate 可选 link 回调，不改变默认行为。

EM-V01 监工开发者只读反例。固定 A01 两次模型主动快照，初始双图和末次腕图，CLIPSeg 三词包含场内黄盒、蓝块和不存在的粉香蕉。对照 D415 人工按第二可见顶面框选 GrabCut、故意跨物体掩膜。保留 mask 响应、不提供给 A01。R02 11871ad4 第3份 Panda 双图验证原哈希和同步单点。仅查接口和可见差异，非自主选择后端或精度真值。

EM-X01 单次非派发反事实，输入 A02 零基第4请求，仅在最后工具正文首部添加由同一 T_base_tcp 最后一列取得的 tcp_position_base_m.x/y/z，其他状态、工具、模型及配置不变。原请求为对照。核实际引用位置、坐标系、下一动作，不验证可行性，不当作闭环成绩。EM-A01–04 后续登记即便 HEAD 前移仍用 f5ccce4 同一执行文件，无控制代码变动。

EM-A05 预登记。EM-X01 改变下一请求但未执行。E03-place 新独立同预算全程开发对照，版本仅在含 tcp_pose 的反馈前添加命名 XYZ（Named），不注入历史答案/目标/动作。不得据此单例断言归因。EM-V02 E01 布局新会话（沿用布局后缀 hold 不作任务），非接触主动观察，不强制移动，检查腕部可见顶面、实际位姿和终答；开放任选区域和专业工具。各一次，无新增预算上限，均沿 A01 模型、种子、保护与开发资源口径。

EM-N01 预登记，复用 E03 物体与初态，无模型、保持初始控制至 F03/F06/A02 三者最长原采样时间。比较相同时间的非目标绿色圆柱位置和接触，核超过5mm位移是否需要手部干扰。原物理分数和干扰标志不改。单独实例不重发旧动作。

EM-X02 A03 原第12回复请求专业分割，实际工具结果已存、下一轮未送达。只读单次提案，以原12请求为前缀，追加该次真实回复及完整工具结果，工具/模型不变。核下一次识别、相机、索引与证据是否一致。无派发，不修改原成绩，不声称专业查询单因素因果。E-M05 对账脚本 peer.py 输入科学家 fbfea18 的 simulation 导出。

EM-A06 E03-place 与 A05 同资源一次全程。基于原代码 release_interlock 和滑块语义歧义补充动作能力说明、当前快照状态和专业结果对应关系，无目标推荐、控制和授权变化。核是否自主选择可行工具和真实释放。止于此组，不重复追成功。EM-X03 从 X02 wire 仅追加按原 mask 的顶面中心包含关系摘要，各 query 都给，不选目标。一次无派发下一回复，核索引是否变化。两项均开发探索，不宣称因果或正式验收。

### E-S04 运动期输入接线

`rua_e.moving.frame(memory,session,raw,ticks)` 接收独立 SelfWorld、当前 session 身份、原子发布的 tap.npz 字节及该次 clock.jsonl 已发布行，返回记录和两台相机 Observation。每个 session 的 tap 只登记一次，后续使用 state/region 查询。速度是相邻 EEF 的差商，时间为原 clock 报告值，不等同 OpenArm 瞬时 Jacobian 速度。capture_ns 是工作进程进入 clock.after 的时钟，不代表真实曝光。指位不提供握持或支撑真值，测量仅在关联时刻成立。调用方须从同一运行实例供数，不以 step 唯一标识跨会话记录。

`python -m rua_e.moving` 对 R02 既有六个运动期输入复算。另查当时实际 wire、图像、身份与请求期控制输入数，历史重放不新增动作、不作为 E 轮自主实验。Clock 发布事件略晚于文件 rename，实时读取若事件尚未到位，调用方应保留缺测并允许之后查询，不据此阻止独立动作。
