# I01-H11 [H]｜共同规划失败反馈接线与独立静态复核

原实现：Monitor cf751621；共同接线、独立核验及本报告：Scientist。固定输入共同28b24f9b、管理f5cc665。非Agent试次，不改A16或S029，不代签Monitor对共同版本的独立复核。

## 实际修改及来源

完整复用监工H11.patch，未改规划器、工具参数、目标、控制、碰撞许可或保护。共同guard_feedback.py SHA256为fb7fec73ab99968e56aed70c274b4e7aab82c68249a640f9ee4ca9251a0869a9，received.patch为7c77251798e9369dd1096e01a196209bc25d1286fb39d7f79321fb7b84d9f8a6，均与原manifest一致。

原H08仅在check_motion正常返回时附规划范围，真实ValueError绕过附件。现仅该既有只读查询也保留原outer handler的error文本/220字符截断，并附来源与范围。源码backend.solve先局部IK，未得解则ik_unreachable且尚未进入路径碰撞检查；其后planner.check报警才返回planned collision。两者均不能证明所有替代运动或任务不可能；全局可行性和执行授权保留未知。其他ValueError不猜原因。该查询不重复附整份execution_guard_state，但其他失败状态反馈不变；写入异常和非ValueError仍传播至原处理链。

只读check_motion原本按当前编码器状态求解，不要求所传snapshot等于当前快照。没有借本次修复增设快照拒绝门槛，也没有因此授予后继执行权限。

## 本机实际证据

- check.py直接编译现有真实OpenArm模型，使用SimpleBody.__new__避免live构造器、初始化积分与渲染，mj_step/socket.connect被禁止。实际原策略MRO调用原check_motion/Planner，恒等、100m及不同引用三查询的新旧原字段逐相同；100m真实ik_unreachable。time、qpos、qvel、ctrl、ops、快照、锁、许可/载荷/支撑登记均不变。原始结果static-native.json。此为静态配置，不冒称已settle真实动态状态或任务能力。
- rua_r05全177项：171通过、6原跳过。新增三测检查局部/碰撞/未知错误范围、原成功回执不变、220字符边界及写入/未知异常继续传播；合成异常仅作接口反例，不冒称真实碰撞试验。
- 现有guard_feedback、guard、resources、progress四模块22项全部通过。第一次误用两个不存在的测试模块导致14项报告中2个导入错误，monitor-tests.log完整保留；改用实际模块后的独立日志monitor-valid-modules.log单列，未覆盖失败。
- 定向16个历史R04模块实际报告53项、17个错误、1跳过，全部错误为旧r03c_data或r02_h_review原件缺失；完整legacy-regression.log保留。不能据177项新回归宣称原113项历史验证全部已复跑；原113日志只有94+19汇总，尚未恢复其完整命令/fixture绑定。不将缺件认作代码失败，也不改测试为跳过掩盖。

资源：新增物理积分0、模型生成0、服务器/真机/训练0。没有改已有成绩、评价、动作许可或保护，没有新在线限制；只读状态变化检查与实际行为收益分别取证。

## 复现

在simulation目录，沿原benchmark Python，设置PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor，OPENARM_SIM_ROOT指向合法已有OpenArm资产根（本机/home/yjd/openarm_agent/sim_ws）。运行`python rua_r05/results/I01-H11/check.py`；`python -m unittest discover -s rua_r05 -p 'test_*.py'`；`python -m unittest rua_r05m.guard_feedback_test rua_r05m.guard_test rua_r05m.resources_test rua_r05m.progress_test`。

限定通过原反馈接线和静态回归；实际模型理解、任务收益、全局可达性、跨本体行为和正式生产采纳均未验证。Monitor原贡献保留，未来共享候选用新编号，不热改原试次。
