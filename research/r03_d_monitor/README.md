# R03-D Monitor研发

起点95bf843，管理7bc78b9d §13，D-M01–06已认领。实际实现/样例执行Monitor，尚未Scientist独立复核。首次模块simulation/rua_perception/observation.py直接复用simulation/viewpoint10.py的MetricView和已有View.geometry，无控制句柄。调用环境PYTHONPATH=src:integrations/codex_openarm_mcp/src:simulation，系统Python+NumPy/SciPy/cv2即可。

首次实际数据调用源为原J054102/0.npz，原SHA a8873cb716af29df78403fc1b3eecb7ea3feb2aa5115e0f8452f6fa5d701e2c3。两相机各查询100×100原生ROI和可见几何，输出附相机/状态/时间及历史标记，不注入评价对象身份。ROI保留源像素与更新内参，明确无新capture；geometry沿原滤波/PCA实现，未知完整尺寸和姿态。只证明保存快照上的真实接口调用，不是新模型/物理积分、在线分割或任务成功。下一步补负控、接Self/World信息和可运行独立本地仿真，零积分样例非D-M05最终交付。

实际接口反例测试4项通过：错身体身份/时刻、非法ROI/内参、mask类型/尺寸/空区域拒绝；合法历史ROI仍可访问并明确历史，拷贝返回值不污染源深度。不是强制最新观测或任务阶段门槛。

隔离运行现状：已有lerobot Python3.12/MuJoCo3.6及SciPy/PIL/cv2可复用；Panda的robosuite/LIBERO包缺失。项目另有OpenArm model/vision原生MuJoCo入口，已定位stock.urdf但pedestal/bimanual.xml及关联mesh尚未定位。下一步优先恢复原资产/适配已有环境，不将替换mesh的几何模型当真实机器人碰撞/操作证据。环境缺口只影响对应仿真实验，观测/几何开发继续。

D-M03首个SelfWorld候选提供实测身体记录、观测关联和TCP到可见表面向量查询；身份冲突拒绝，历史样本仍可按ID访问，未知速度/持有/未来不伪造。无任务阶段、动作调度或评价真值输入。状态与观测必须同frame/time以避免混时向量；这是数值结果适用条件，不剥夺Agent继续访问历史原始证据。5项接口测试通过，具体模块见simulation/rua_perception/state.py。后续接真实动态采样及共享Information契约，当前非连续在线身体实验。

已按原simulation/setup.sh固定上游e7deadedb4efab16f7ae9dae0261bcefc726ae6e恢复OpenArm资产至~/evorua-sim-runtime/assets，复用既有stock.urdf和已装MuJoCo，不触碰生产ROS；下载/编译及许可证仍待实际确认，不称仿真就绪。

## 首次本地实际物理与双相机采集

运行ID DM-baseline-2b5721e4fdb14d8586620f127191140e，原始位置~/evorua-sim-runtime/experiments/同ID。上游固定e7deaded（Apache-2.0，LICENSE已读），原项目model.make/vision.capture，既有stock.urdf，MuJoCo3.6.0/EGL；不是科学家Panda3.17运行环境，不混合成绩。新建两个初态：单红盒；蓝/黄盒双目标布局。每例使用原backend默认q0及对应位置控制参考，执行500次mj_step后各采d415/d435原生640×480 RGB-D及T，实际物理时长各0.5s，有限状态通过，末帧4/8接触；全程接触/状态trace与NPZ保留原目录，散列见summary。末帧接触不自动等于危险/安全，尚需按实体核。

实测总1000物理积分、4次相机RGB-D采集，模型调用0，无真机。此为固定身体参考的环境/感知基线，不是自主操作、成功抓取或Panda控制回归。仿真源内参当前沿model.K fallback，不能称真机实测标定；双相机capture源与采集时间真实记录。后继接Observation/SelfWorld并做可见对象/遮挡/多视图差异及Agent任务，而非停在环境编译通过。

## 可复现新鲜观测链路（第二批，真实新增1000积分）

已保存实际运行脚本simulation/rua_perception/capture_baseline.py：OPENARM_SIM_ROOT=~/evorua-sim-runtime MUJOCO_GL=egl PYTHONPATH=simulation，使用既有lerobot Python运行，输出独立DM-capture-ID。每例500积分并记录body关节位置/速度、实测TCP、相机RGB-D/K/T与time；summary列完整源配置、物理dt与接触geom名称，不向感知接口传物体状态或评价真值。可复现实验与首批不同ID，原首批不覆盖。

第二阶段analyze_capture.py用系统Python和PYTHONPATH=src:integrations/codex_openarm_mcp/src:simulation运行，调用Observation/SelfWorld和原openarm_mcp.segment GrabCut，再复用View.geometry。四帧调用均正常（d415单物体布局3区域、双物体布局4区域，d435各1区域），**不是物体计数或目标识别成功**。固定诊断ROI来自开发者，不记Agent自主感知；可能含桌面/背景、拆分或合并，未核目标身份和实例几何准确性。没有语言模型推理，也未宣称SAM3等效后端。ROI/GrabCut只是已有成熟可选模块的真实委托，目标描述不经过语义验证。

fresh_perception_output.json记录实测body、来源SHA、区域/可见几何及不确定性；fresh_capture_summary.json记录物理配置与traceSHA。原NPZ/trace在独立runtime目录，不重复入Git。第一批1000+本批1000=累计2000新增OpenArm积分，模型0。原始材质/形状/控制器参数未修改，非抓取成功或跨本体策略迁移；OpenArm/Panda源内参约定差半像素已适配K输出，不照搬本体尺寸/阈值。

## 本体适配与采样缺陷纠正（候选，未重写旧证据）

body_profile.py从实际编译模型查询19个关节的名字、类型、限位单位与TCP，control_authority/执行验证均false。核查发现原capture_baseline最初保存arm_q[:7]实际是**左臂**，而TCP是右臂；旧fresh输出不应被当作右臂关节/TCP一致性证据。该缺陷未影响相机RGB-D、区域几何或物理trace，且旧数据没有进入Agent或学习，但身体关节关系主张受影响。现候选按openarm_right_joint1–7的实际qpos/dof地址采集并携带joint_names，不照搬Panda首7索引。旧原件保留，下一个新ID定向回归。

另在采集前显式mj_forward刷新post-step派生TCP/相机变换，避免mj_step后的qpos与派生几何跨积分时点。原trace联系人来自积分求值而qpos为post-step，现显式标注，不把其混当同瞬时碰撞快照。新增TCP速度J(q)qdot是本体数值推导，非外部实测或停稳认证。两个修正均需新ID验证后再声明实际运行效果。

本机没有发现既有GGUF/相关模型权重，11439未监听；暂不能按现有本地模型授权执行完整Agent自主任务。固定感知/状态实验继续，不能将无模型的固定ROI冒称自主感知。未擅自调用付费API或下载大模型。

修正后新ID定向验证完成：corrected_capture_summary/ corrected_perception_output保留两布局各500积分及四帧查询，实际arm_joint_names均为右臂1–7，TCP速度有限、采集前运动学刷新生效。旧错误映射结果保留且不用于身体关系验收。累计新增3000积分，全部固定参考/诊断、模型0；无自主操作成绩。下一步与共同候选7c77d1b增量接线，不覆盖原控制入口。

## D-I00接续与D-M06持物原档核验

本分支ff0ab48双亲合入科学家共同候选7c77d1b，AGENTS自动无冲突且监工职责保留，未改其物理执行文件。从仓库根正确PYTHONPATH回归5项通过（先前在simulation目录使用根相对路径的导入失败已识别为运行目录错误，不归因实现）。原handoff五件hash复核通过，报告J05几何重算微小浮点差异，不隐藏差异。

独立loaded_audit.py核原manifest/原files.json、2600积分前扫描、7段尾、执行与接触实体匹配。12步维持和5步评价延续的实测夹爪ctrl不变、双指同时接触、物体无支撑，实际推进0.60/0.25s，相对物体位移分别约0.609/0.136mm。物体高度参考明确用初始化末端支撑高度，不将reset前/后混作提离量。支持该单例物理保持，不支持广泛稳定、物理停稳或新Agent自主成功。

同时发现这份**历史**S03-loaded七条段尾pairs.time仍0，a11记真实时间，积分前时标和接触一致；与旧缺陷相符。handoff补原档不等于补跑修复版，不能因日志刚交付就说时标修复已实证，也不能说当前代码修复失败。当前copy.time静态修复继续保留，修复后新日志实际时标须在其真实适用批次核验；不重写历史。DEBT-004本例原档缺件已补到，时标验证主张仍按上述边界，不整项自动关闭。

## 服务器推理接入（东哥本轮明确授权）

东哥确认服务器已连通，并授权“服务器随便用”。2026-12-18只读检查四V100S均空闲，现选择GPU0，未动其他进程。既有本地Qwen3.5-4B权重、vlm-s9环境Torch2.6/cu124/Transformers5.3复用，不安装依赖、不下载模型、不训练。旧固定release a3ff19948acb413416249b2eda850039ea58aa24/native21.py负责processor和原生工具解析；新增loopback JSON桥只接请求并保存wire/response，非机器人写入口。进程由nohup独立启动，服务器PID876048，路径experiments-lite/r03d-monitor-inference；启动不等于模型就绪/推理成功。

原native21单次512输出及16384上下文、原生单工具解析为沿用服务实现范围，后续实验须披露，不把长度/解析拒绝归因Agent认知。与Scientist桌面模型/processor不同，不直接比较成功率证明接口因果收益。桥仅绑定127.0.0.1:18439，SSH访问；未知推理不自动重发，原请求/失败都保留。现授权不扩大为训练/付费/真机或覆盖他人工作。

## 第一轮真实模型自主感知请求（失败保留）

DM-agent-ac385909f44f423c9f83d36e66ac4224，4B服务GPU0实际推理1次，1138输入/184输出/1322总Token，墙钟11.812s。真实任务为双物体布局的视觉识别/关系及按需取证，不提示ROI答案或动作顺序，无运动工具。模型识别蓝/黄物体并自主选择D415 [300,200,600,400]区域且geometry=True；旧native21.parse对非string统一json.loads，Python风格True导致native format拒收，工具未派发。请求意图已出现不等于实际取证成功；该试次标接口解析中断，不作认知负监督。原wire在本地runtime及server experiments-lite均保留，轻量protocol/events/原响应入Git。

准备对schema明确boolean且值精确True/False做局部规范化（不eval、不改变字符串/代码/其他类型），需离线正负控后用新ID试验，不自动重发原未知/失败请求。原生worker仍为固定原件，只在独立runner适配，不改历史成绩或科学家执行入口。首轮不证明空间关系陈述正确或Agent主动运动能力。

## 首个已完成自主取证闭环（不接受正确场景理解）

DM-agent-f82002bf25224d4c9ad0b460fe89f3fe，两轮原始4B响应共5174Token，一次自主inspect_region，实际GrabCut/可见几何/原生ROI图像返回后终答。初始请求与首失败试次一致（解析器类型规范化单因素），但这不是原试次重打分。接受模型自主选工具、相机、区域及停止的存在性证据，未发生观察位运动。

不接受任务正确成功：模型把未经语义确认的GrabCut区域对应蓝/黄目标，报告蓝物体约0.22×0.15×0.10m且把world质心称相机坐标；实际工具source.frame明确world，区域/物体关联未建立。固定仿真配置仅评价侧检查：盒体全尺寸0.05m；局部可见几何不能支持远大于本体尺寸的单物体结论。区域可能含背景/机器人或合并目标，具体mask归属需图像核验，保留“待人类现实经验校验”，不预定单一认知归因，不生成负监督。工具feedback语义与模型证据利用仍需改进，不能用工具调用成功掩盖输出错误。

完整两份wire（原SHA+gzip）、响应、工具events与协议归档至私有RUA-experiments/research/r03_d_monitor/DM-agent-f82002bf；本目录仅摘要，不重复图像大文件。首失败1322+新试次5174=已知6496在线Token，负样本保留。固定接口测试/离线反事实不算新增模型请求；服务器GPU0单卡、其他卡未使用。

## 区域—几何证据关联候选（尚未证明改善模型）

Observation.region_evidence提供按原观测+camera+实际mask内容散列的region_id、R显示标签、显式world坐标/米、semantic_object_id=null及仅掩码轮廓的ROI副本。标签不揭示物体答案、不使用仿真对象状态；原生未标注ROI仍保留。region_id为测量身份，不是持续物体身份，不将不同视角/不同分割自动合并。

实际两次GrabCut重复诊断产生不同mask散列（最初把两次结果必须相同写为检查而失败）；因此不宣称后端确定性或对象身份稳定，不擅自全局设seed掩盖差异。受控相同mask测试验证ID相同，mask改变ID必须改变，语义身份未知/世界系明确。6项接口测试通过。模型试次将用新ID，保持原始两次结果和所有失败，不以本候选视觉标注替代原图或假装获得新视角。

第二自主取证试次DM-agent-ccdb02202cd142328ec27bb8920f8837已完成，两响应5590Token/1自主ROI，掩码关联候选未证明改善，完整证据私有实验库归档。实际检查模型可见图确认GrabCut大区域混入桌面/机器人；任务未正确完成，不归因单一模型或工程错误。两闭环均静态取证，未主动运动，累计已知模型12086Token。后继优先核服务器已有clipseg-a33权重与项目原worker，不新下载大模型。

CLIPSeg专业后端实际探针：服务器既有clipseg-a33/model.safetensors SHA d00ca85d6b859f9d07b7cfb8ef26fe9771cb275b34c9368f2ecf603139307f55与原worker固定值一致；使用原worker，仅适配固定模型目录及Python3.10的hashlib.file_digest兼容。CPU推理，两文本blue cube/yellow cube，每项原threshold=.5产生一个候选区域，最大模型响应约.934/.938；这不是校准概率或物理正确证据。返回概率图真实输入原segment(...prediction=...)与MetricView.geometry，结果clipseg_probe.json。不新增下载、不改分割阈值、不从仿真对象状态生成mask；探针query由开发者提供，非Agent自主工具调用。完整原worker执行仅路径/哈希API适配，尚未接入Agent选择；后继核实际mask归属/几何/负控及许可证来源，不以单例分割数宣称通用语义感知完成。

## R03-D 可复用接线与边界（监工，2026-12-18）

监工执行与开发，科学家维护共同入口，未代签独立验收。实验索引见私有 RUA-experiments 的 management/stages/R03.md §13、research/r03_d_monitor。执行环境为隔离 OpenArm v1 MuJoCo 3.6.0，复用原 simulation/model、vision、backend.Sim、study.D 与 evaluate。模拟红块候选及控制内的对准、夹持和抬升是原有组合能力，启动该能力只能计一次模型选择。限已适配物体；不把颜色检测当通用语义；不把仿真触指信号当实机传感器。无 ROS 或真机派发，原规划与保护未改。

- 在仓库根设置 PYTHONPATH=src:integrations/codex_openarm_mcp/src:simulation、OPENARM_SIM_ROOT 指向现有资产、MUJOCO_GL=egl，使用已配置仿真解释器。python -m unittest discover -s simulation/rua_perception 和 python -m unittest discover -s deploy/monitor 为离线测试。命令中的 python 指该解释器。
- 共同入口可仅导入 rua_perception.observation、state 与 body_profile，无需服务器。Panda 回执与 OpenArm 测量分别适配，禁混 site/工具身体姿态、双滑块与实际开口。project_translation 仅按快照做换系，不猜意图、IK 或真实结果。
- 可选 professional.delegate 仅在明确启用的试验端使用，固定 SSH 别名与已核 CPU worker，原 worker 由 integrations/codex_openarm_mcp/perception_worker/clipseg.py 结合 deploy/monitor/clipseg-server.patch 生成。参数经 stdin 送入，输入输出及错误存独立目录。CLI agent_trial --professional 为静态条件，图片不随调用更新，运动试次由 physical 或 embodied 复用现有 Sim，随模型请求获得新帧。仿真在调用间暂停；历史回执不作持续时间。代码导入不触发服务。
- 5cc5865 是原 eager 试次，2de5a23 使用 deploy/monitor/query_tiles.py，ec1887e 为独立开发者固定对照。af8ead5 首次实测触指和轴向，c04d266 仅补明确未分配操作的拒绝详情，9acfd0e 补显式基座方向。不能把版本间差异当成单因素因果。query_tiles 复用已安装 Transformers 5.3.0 的 Qwen3.5 eager 算子（Apache-2.0），沿查询轴分块，未变更键维、上下文和模型权重，非严格数值等价。
- 复验脚本 review/live_views.py、body_transfer.py、command_effect.py 使用已归档的试次目录；d_series.py 基于固定 0ffff05，需具备对应 Git 对象。前向重算不增加积分。实验证据不回灌模型。运行时无需读科研归档。
