# [H] S04最小动态委托接入 · 隔离候选
Scientist，2026-12-26。复用r04b_watchdog/r01_session/panda11既有像素变化监视、OSC朝实测姿态制动、原接触保护及回执核验，不实现新控制器。未正式采纳、Monitor待核，不改正在运行的S007解释器。

旧panda11将watch_pixel许可绑定dynamic cue、clock.start空、count>=81、闭爪及已证离桌负载。因此普通SensorClock与R06 SignalClock不能使用；第一次转移后的合法再委托也拒绝。81步是旧固定抓取重放节奏，不是通用物理限制。

候选仅扩展已隔离continuous sensor worker的显式watched translation：仍要求已闭爪、facts准确为empty=false/supported=false/opposed_recent=true，其他状态或worker拒绝；原固定cue分支继续可用。无watch参数的命令行为不变。每次监视的start独立绑定实际派发前count，结束watch_result用该start，不依赖旧实验clock.start。制动实现、2步制动核查、接触/负载/执行隔离原样复用。像素变化表示观察条件变化，不自动说明任务变化、碰撞或需要反向运动；后继须Agent重新决定。

30项R06零积分/零生成测试通过，含新增空载/支撑/未知事实、错误worker、非闭爪、混合参数、越界像素等负控；worker语法检查通过。尚未暴露新工具，未执行此候选物理试验，未宣称真实停止或恢复通过。后续把可选监视绑定当前合法snapshot/像素并交原执行器，提供Agent选择权限，真实新ID验首控制/制动/停止确认及合法后继；不能用合成测试代替。

本修改影响panda11共享仿真worker，属于L3候选隔离验证，正式采用仍需监工独核及团队裁决。OpenArm不适用，不改其后端或权限。旧S001–007原运行版本及成绩不变，配对S008若继续沿冻结源码启动，不能暗用候选扩展。未知S006不恢复。

## Agent可选入口增量
R06启动器显式 --motion-monitor（要求已有plan-images与sensor-stream/duplex）才呈现monitor_next_move。Agent从当前snapshot选择agentview像素，工具读合法RGB作为比较基准，不移动；下一个直接move才挂原watch_pixel。预览/专业计划不会暗中携带监视，其他动作仍走原路。若身体/快照已变，拒绝该次过时监视请求并清除挂起，下一次显式普通move仍合法；不会把“要求监视的动作”悄悄降级为无监视执行。闭爪/载荷/安全许可仍由原worker核验。

34项零积分回归通过，新增当前像素选择不写身体、过时监视拒绝后普通move合法、unknown/重复身份、实际move与preview分离测试。尚无模型自主选择本工具或真实动态停止证据，下一新实例检验；不改变S007/S008冻结组工具。参数/原图、调用来源、调度与真实执行反馈分别可追溯。

真实解析链补验：原生monitor_next_move参数穿过PlanReads/DuplexSession解析保持原值；与move同批拒绝，避免尚未返回调度回执便执行依赖动作。实际启动器仅显式flag注入mixin，默认入口不呈现。包含上述检查共36项零积分通过，尚未提供物理证据。
