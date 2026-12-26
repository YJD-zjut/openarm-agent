# [H] R06D001 静态像素监视接线
Scientist设计/执行/自核，Monitor待独核，零模型。固定运行c5deb53e，actual driver/worktree见g-attempt原件。蓝区像素[123,248]由当前合法RGB选择；已核S007前8动作重放到107步，再显式正Y80mm watched move到120步。实际motion_completed，unknown=false，原watch制动字段为空。9项操作身份链与原watch_result核验通过；后继read_body_state合法。开发者固定前缀/目标/选择算法，不计自主经验或任务成功。

原件runs/d6091d81e04040299b6a91c9c758a299，Scientist保管，51件摘要、13件便携包，完整二副本未核。python -m rua_r06.monitor_witness_score runs/d6091d81e04040299b6a91c9c758a299复算，score.json保留实际TCP位移及monitor，无训练资格。原队列准备作业因冻结S008未知退出、无物理；本ready2是其后新准备作业且只执行首次D001物理。修复Monitor所指出变量污染与像素校验后才启动。

未验证变化触发制动、后继普通物理运动、任意抢占、自主像素选择或语义风险。后续D002需覆盖这些适用的物理环节并事前补充实际后继范围，不用本静态通过推断整体S04通过。保留S008未知，未放宽保护。
