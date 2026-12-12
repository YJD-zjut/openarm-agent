# OpenArm Robot-Use Agent · V3.0 开发记录

## 决策边界

V2.6 已把右臂基础动作从抓取阶段解耦，修复 MCP 类型和状态解释。根目录 YAML 图仅供早期演示，但旧 MCP SkillReader、runner、observation_pose、continuation 仍导入 external 包的 grasp_cycle_choices。V3 取消这条依赖，planning 包延迟导入旧验证器。action_evidence 按动作检查已生成证据，不接收阶段，不生成后继。旧图由回放测试保留。

Codex 选择工具、坐标系、参数、证据与恢复。MCP 的 SnapshotStore 保存观测，RunContext 绑定参数，AttemptJobs 管理操作身份、锁和查询。执行进程独立复核当前状态、驱动身份、持有参考、哈希、轨迹、碰撞与停止条件。申请被接受、计划生成、控制器成功、物体达到目标分别判断。未知执行禁止重复提交。接触候选不证明物体被夹住，FK 不能证明物体随动。未改变控制增益、阈值、速度和碰撞矩阵。

| 入口 | 接口及限制 |
|---|---|
| get_adapter_capabilities | robot 字段返回右臂 URDF 关节范围、TCP、夹爪与相机说明。实际注册以 tools 为准。stage 是历史适配器级别 |
| get_robot_snapshot / get_camera_image / get_camera_depth / get_camera_intrinsics / get_robot_state | 按 camera_names 或单个 camera_name 请求。decision、full、深度资源、关节与编码器 FK 按需使用。association 为主机接收时间跨度，无硬同步保证 |
| execute_robot_action | move_relative 的 frame 为 base 或 tcp，translation_m 与 rotation_vector_rad 都是三维向量。基座旋转绕当前 TCP。gripper_command 可选 open、close、release。输入 assessment.holding_state 和 reason，闭合还需 ready_to_close 及 concrete_blockers。独立动作令旧预览失效 |
| get_operation_status | 与旧 get_grasp_attempt_status 共用操作。新动作显式 after_operation，查询与重复提交不得触发重复运动 |
| get_available_skills / validate_skill_proposal | 可选抓取证据与快照绑定。evidence_supported 替代 graph_admitted。动作后不再自动取 next_skill_context。无关能力不受此目录限制 |
| prepare_grasp_preview / check_grasp_plan | 保留红方块现有候选与隔离诊断。固定尺寸、目标 ID 及接触语义仅属于此能力。一般物体几何不能直接传给闭爪执行 |
| prepare_skill_execution / execute_skill | 独立准备和执行签名一致的当前包。示教观察位不要求识别方块，仍需当前有效 D415、适用性判断、起始参考和完整规划。接触附近保留专用退让。非载荷成功相对运动后，可用新 D435 目标证据重新准备接近，不伪造到位记录 |
| execute_grasp_attempt | 自选组合工具，内部保留 approach、visual_align、grasp、lift 及复核。对准消费接近目标、闭合消费双爪几何与已对准参考、带物脱离消费接触回执和场景模型。单步延续也检查父回执，不开放无参考的任意跳步 |
| 尚无通用动作入口 | 任意绝对位姿、裸 IK、开放物体抓取和完整放置。现有求解、规划、附着和释放实现可复用，尚未统一验收 |

## Scene Engine

运行时实现位于 integrations/codex_openarm_mcp/src/openarm_mcp。独立 --bridge --scene 只需观测、FK 和标定。兼容 --grasp-preview 同时注册。Python 直接使用 SceneEngine(store, CameraCalibration()).call(operation, **args)，对应 MCP inspect_scene。校验规则见 scene_engine.schema()。场景工具无执行、任意 URL 或文件参数。

| operation | 输入与输出 |
|---|---|
| view / pixel | snapshot_id、camera 为 d415 或 d435。pixel 另传 uv=[u,v]，原图像素。返回来源、坐标系、米制值或明确缺失 |
| segment | 同一帧及英文 description。可选 threshold 默认 0.5。传 roi=[左,上,右,下] 时改用 GrabCut，此时语义来自 Agent。返回按面积排序的连通域、分数、measurement_id。至少 20 像素，最多保存 32 个区域并报告截断 |
| scene / object | scene 列出最近 128 个会话测量。object 传 measurement_id，可选 include_mask 以 ImageContent 取 PNG。包括可见点、深度 MAD、AABB、PCA OBB、条件法向。尺寸和姿态不完整时保留未知 |
| relation | measurement_id 和 other_id。共同坐标下返回后者减前者。segment 可传 same_object_as 指向已有测量，仅单实例，身份为 Agent 假设，原始来源单独保留。不可见不清空，不自动融合，不推断夹持 |
| surface | 同一帧及可选 footprint_m、include_heightmap。RANSAC 和协方差拟合，2 cm 网格，最大高度与可见平面覆盖估计。光学坐标下仅为主平面。候选不能证明支撑、无障碍或可达 |
| collision | measurement_id、可选 include_voxels。仅生成单帧目标可见 AABB 和局部残余 25 mm 体素。版本绑定观测和几何。原始快照被逐出后不再生成。无生产写入能力 |

D415 固定外参来自封存共板解。D435 使用配对关节 FK、手到 TCP 的逆偏移及手眼矩阵。检查序列号、批准配置和源哈希。采集时对齐像素仍保留深度相机 Z 值，按 depth_from_color 修正。复用 validate_rgbd 的 25 ms 同时钟条件和零畸变约束。D435 缺关节时只输出光学坐标。局部滤波会误删薄片和多层结构，法向存在正负歧义，不做完整位姿承诺。

## 部署和回归

本机 ~/rua-perception/env 基于 lerobot-py312 创建独立 venv，共享基础 Torch 和 Pillow，仅在 venv 内安装 transformers 4.49.0、huggingface-hub 0.36.2 等。该 hub 版本不满足 LeRobot 0.5.2，禁止用该环境运行控制。原环境未安装替代依赖。模型 CIDAS/clipseg-rd64-refined 固定 999e0328d9e10b484360c477313983f9afdd7050，~/rua-perception/clipseg 下放 config.json、merges.txt、preprocessor_config.json、special_tokens_map.json、tokenizer_config.json、vocab.json 和 model.safetensors。仅固定进程、离线本地文件、哈希校验、CPU 推理，进程每次冷启动。外部模型文件不进 Git。

基线迁移 79e56c2，动作 fa7a1ee，几何 c93fc7b，分割 3531381，场景 9beb04c，MCP 与私有验证 024e226，独立感知 d5791f8，负载检查 3bc0c96。主机离线 MCP 回归 622 项。根目录八组 89 项通过，ROS 消息往返另在系统 Python 通过。完整站点依赖见归档索引。未运行全项目所有历史测试。

## 后续真机验证

在获得运动授权前仅做只读采集与隔离重放。先复核安装、外参、TF、时间配对、可用磁盘、真实场景及停机手段。实验分别评估知识与视角选择、空载平移旋转和夹爪、视角变化前后新增可见面及深度、独立动作组合、候选抓取与物体随动、放置区域与释放复核、规划失败和部分移动后的恢复。保留原始请求、实际反馈、耗时和独立结果，不能仅以工具状态评分。视角测试区分允许不动与确实需要新证据的条件。开放物体从积木、橡皮、海绵、笔、瓶盖和小盒做跨类盲测，按遮挡、深度、滑落、夹持跨度和滚动风险分别记录。未解决自体滤除、遮挡、附着去重、地图失效与计划版本绑定前，影子输出不能替代生产碰撞检查。
