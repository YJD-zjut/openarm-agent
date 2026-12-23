# I01-H05–08 [H]｜监工已有最小接口候选接收与集成

原实现Monitor：H05 217ff8c、H06 d9984d8、H07原f90cb34、H08 92f2a26；Scientist按固定管理b123461四个原patch逐差异复用、自主核验并接共同隔离候选。各源SHA、输入基线和原patch均保留。未代签监工原物理/服务成绩，正式采纳仍按原制度。

## 实际接入

- H05只补复合抓取尺寸是兼容范围、非夹爪完整物理开口的说明，不改原36–78/46–75等值、schema或动作空间。
- H06身体查询补实际模型重力和其反向up及来源；零重力up未知，不混作相机向上、桌面法线或目标真值。查询仍纯读，不改变m.opt.gravity。
- H07复用三行叶deepcopy修复，after_operation说明不再经共享schema对象污染pixel/index等叶。原数值/校验要求保持。
- H08原check_motion补collision_scope：说明已编译模型、登记载荷/支撑假设，真实持物和可见几何完整性unknown，不新建规划器或权限，不泄漏登记对象ID。

H06作业signal补丁没有对应共同isolated_job.py，未盲目创建/迁入远程作业框架；该部分仍在监工原端，必要时另交完整依赖/验证。不以未接这一独立脚本阻塞上述只读说明和真实缺陷修复。

## 独立本机证据

check.py未实例化Sim；实际model.make编译已有资产、mj_forward及原query核验hold/relocate两配置。mj_step和socket.connect均被测试陷阱禁止。两任务cfg/prompt/budget/原工具schema不变，仅两项description增补；原身体查询数值除新增physical_reference及源码SHA外逐相同。静态模型副本改成零重力作负控，当前d的qpos/qvel/ctrl/time逐字节不变。没有初始化积分/模型调用/服务/真机。

第一次未设置OPENARM_SIM_ROOT，编译前FileNotFoundError（.external/assets路径不存在）；该异常出现在工具输出，未落独立原stdout文件，保留此缺口，不声称首次通过。使用现有/home/yjd/openarm_agent/sim_ws资产根后通过，未下载/安装/改全局环境，入口XML与URDF的SHA见audit。环境变量是本次命令级配置，不写共享bashrc或默认修改生产配置。

165项rua_r05回归159通过6原跳过。另四个既有监工模块22测通过。扩展尝试包含semantic_view_test时28测有6错误，原因是其setUp硬编码监工设备原run/JSON缺失，完整失败monitor-regression.log保留；不将缺fixture伪装通过/模型错误。该模块未修改，完整语义服务回归请监工用其原件限域复核，不要求重跑实际SAM/动作。

## 可复现命令与边界

在simulation，沿原PYTHONPATH并设置OPENARM_SIM_ROOT=/home/yjd/openarm_agent/sim_ws，benchmark/bin/python rua_r05/results/I01-H05-08/check.py。输入before-json与before-query源码存baseline，非依赖临时目录；资产目录按合法部署位置适配，使用固定清单核验。unit日志含真实命令错误与skip，不以数字冒称所有平台测试。

本次仅最小接口/说明修复，无任务流程、控制增益、碰撞/接触/释放权限或学习监督修改，不改变Panda S029原成绩。未来新OpenArm隔离会话可选入口，未重新执行服务器/真机/Agent，无认知理解或任务收益主张。
