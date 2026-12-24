# R05-B05 [HC] 独立交核与共同候选

2026-12-24 10:27–10:41 +08，Scientist 对 Monitor 既有原件独立复算、静态实际接口核查。Monitor 实施并执行 B01/B03，Scientist 未接触服务器、未重跑自主或开发者物理。Monitor 独核本方 B04 见管理5519305；共同集成待交核和评议。唯一共同隔离入口 research/r05-integration，从 d9612654 快进，非生产。未修改 OpenArm 物理写入归属。

## 监工交叉复核

管理 ec731b3，research/r05_monitor 下 M05-POST17、M04-B01A/D/F/G/H、M03-B03D。cross.py 直接读取三个 tar（cross.txt 给 SHA256），与 Monitor 脚本分开复算。

- B01 开发者见证，A、D 前 887 个 time/qpos/qvel/ctrl 样本和接触日志都与 A17 相同。最后共同记录 8.870 s，勿混为 8.876 s 观测。A/D 上传 19/25、32/42 件逐个对清单，不包含异机全镜像。D 提离 81.3655 mm、横移 92.5559 mm、末尾双指脱离且桌面接触 4.10 s，撤离 TCP 上升 81.515 mm。只证开发者改点可行，不能归给 Agent。
- b0bdd1d、5732837 的 PreviewRelocate / TransportSearchFailure 选入候选，实际代码同 Monitor，未选入远程启动器。复用原实测 qpos 和登记载荷变换，原 SimpleRelocate 任务配置，静态 mj_forward，阻断积分、运动与网络。五个点经真实 check_placement 派发。陈旧快照拒绝，查询不改变实测状态、载荷与操作号。两原点在当前高低及基座 yaw 族所需最短腕距分别至少超出上界 85.91、212.76 mm，第二点中心还越桌边 70.21 mm；不外推倾斜姿态。近点 (.28,−.2) 名义可达，不能据此授权执行。额外 361 个 yaw 仅作几何界的反例检查，非规划器候选约束。
- A18 G/H 限定静态复核，借 A17 同载荷重建，未独立证 A18 原关节同一性。(.4,.1) 九次 transport_ik；(.3,0) 五次 transport_ik 与四次 lower_blocked。首次严格逐值比较失败，保留 static.txt 的四个原差值，最大绝对差约 4.31e-9 m，来源未定。离散阶段、顺序、角度、对名和符号完全一致。10° 为 D435 外壳，20/30/45° 为支架，另一侧均为左手左指。预测扫掠间隙不代表发生实碰，也不能证明新增提示会使自主改判。_blocked 原样返回 bad，默认不开，合成块名已检脱敏。未扩大执行权限。
- B03 S32/S33 四个 wire 分别与 A17 41/42 除身份字段外一致；逐个回连 worker、bridge 和响应，分段 token 串重构等于响应，每对模板、输出 137 ID 全同，均继续取图。峰值报告 27.205→19.172、27.642→19.427 GiB，耗时均上升，两侧 release 报告 PID 消失。认可本次低峰值，不支持解决所有 OOM 或稳定加速，不归因到 B02，原核重放也完成。未重新验证服务器实时状态。

## 回归

simulation 目录执行 bash rua_r05/results/B05/regress.sh /path/to/RUA-experiments/research/r05_monitor 。需原本机两个历史 runs 根及对应依赖，参见 I01-historical。regress.log 保留实际输出。186 与 35 项有交叠，不相加；H14/H15、八组 Duplex 原件、B02 活动复查、B01/B03 原件及静态复算均比对；S030/S031 两包哈希和原结论再算一致。S030 未知仍隔离，S031 正例保留，不等于已做新端到端保持实验。管理 92135e0 至 ec731b3 的 A16/A17 及两组 M05-POST 原目录无差异。无新增评价、监督或能力授权。离线核验不能替代自主恢复。

## 固定版原件索引

运行实现 c3be2d3f，交互重放与回归 7766ec46。B02 单次诊断 c8b6f26a，B04 e8e54527 / 7af09efe。B02/B04/B05 文件 SHA256 与长度在 originals.json，B04 每例全清单另见 ../B04/index.json，入包标记为真者可远端复核。原运行完整目录位于 Scientist 台式 sim_ws/hc/r05-common/simulation/runs，2026-12-24 本地重算，不声称所有文件有异机备份。在原环境从 simulation 运行 python3 rua_r05/results/B05/index.py | cmp - rua_r05/results/B05/originals.json 。管理原包由 Monitor 持有，指纹见 cross.txt。B183 单次实收后决策见 ../B02/receipt.txt，B04 独核见管理 5519305。本次只快进隔离共同候选，未启用任何新服务或变更默认部署。
