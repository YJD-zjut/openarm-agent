# R07-A · 跨操作取证与交评复算

[Monitor][HC] 2026-12-27 北京。[阶段工单](https://github.com/YJD-zjut/RUA-experiments/blob/main/management/stages/R07.md) · [监工原件与复核入口](https://github.com/YJD-zjut/RUA-experiments/tree/main/research/r07_monitor) · [科学家三组与协议](../rua_r07/README.md)。基线 71558f5c。Panda 原试版本 1ef33418，交付 dc1e526c 已含监工 8f264064 的交接实现。此目录不在生产入口。

## 读写契约

- [handoff.py](handoff.py) 由采集方绑定 run、本体、订阅、采集序号、原始曝光来源、证据摘要、任务出现次序及状态。每个来源一份 Handoff，由单个所有者更新。last_for 只找当前任务下已采集的最后一条，旧来源仍能 read。即便两次任务同文或画面同像素，也保留来源和时刻。contact_changes 只提示相邻采样变化或空缺。
- acknowledge 前调用方须核对实际请求、响应及精确送达子集，按消费者和交付身份确认。不可按已发、最大序号、标题或旁路 ACK 代替主路实收。此实现只在会话内持有索引，重建沿用原日志。记录相符不赋予适用性或授权。
- [pull.py](pull.py) 是 OpenArm 隔离仿真可选混入。只在显式委托 during_motion 时，从原订阅读取本次写入中满足 after_s 的第一组新采样。原控制器仍独占写入。返回给主路的是引用，可自选 read_motion_review() 查本会话目录，或按 review_id 取历史意见。操作返回时截断读取范围，防止排队任务读入后继动作。pending、未确认前缀和读侧错误均不派发或重试。原写侧异常继续向上传播。
- 不跨客户端共用可变推理状态。读线程仅收归档输入和专用客户端，一个进程内工作线程串行读取，退出 review_session 时等归档，调用方仍要处理客户端异常或无响应。两个 Python 对象不能保证服务独占或真实并行。工具定义和能力由原策略继承，无固定任务决策或自动提交。

隔离驱动接线见 [witness.py](witness.py) 的 Fixture 与 main。复用 [MotionReview](../rua_r06m/motion_review.py)、[OpenArmFeed](../rua_r06m/openarm_feed.py)、原 Single/Pair 和 study.run。W1 的 Caller 及 reader 是开发者对照，真实仿真和原图，主路脚本、旁路摘要夹具，**没有模型推理**。模板中的模型名、usage、默认端口均不计实际请求。无需启用本候选即可使用原入口。撤回选择该混入的隔离驱动即可恢复原调用，完整阶段回退为 71558f5c，不覆盖历史结果。

## 已有原件的离线复算

在仓库的 simulation 目录，使用已有含 numpy、Pillow、scipy 的 Python，不开 -O。以下是独立持久作业的命令参数示例。每个作业需使用自己空的 R04_OUTPUT 目录，V4 的第一个参数为 V2 输出目录。只读脚本不调用模型或仿真。原件使用 dc1e526c 的完整 results 子目录，稀疏检出时须先取得真实分包。

```bash
set -e
roots=(rua_r07/results/R07S001 rua_r07/results/R07S002 rua_r07/results/R07S003)
out=$(mktemp -d)
mkdir "$out"/{V2,V4,V6}
R04_OUTPUT="$out/V2" python -m rua_r07m.panda "${roots[@]}"
R04_OUTPUT="$out/V4" python -m rua_r07m.counterexamples "$out/V2" "${roots[@]}"
R04_OUTPUT="$out/V6" python -m rua_r07m.phase "${roots[@]}"
```

V2 读取原包，不导入科学家的评分器。逐件核哈希、双图像素、主旁消费者、控制、时间与物体效果。V4 对账闭爪几何、混合批次、原图错配负控及隔离后只读机会。V6 把每条末端位置与**同一控制步**完整的积分前和段尾记录逐值比较，保留多解和缺项，不据此校正相机时钟。几何、接触与信号真值仅供退出后检查。V1/V3/V5 的本端解析失败另存，未改原试次。

[test_pull.py](test_pull.py) 与 continuation 联测无物理写入。[replay.py](replay.py) 仅在原 S023、BPLACE1 和双游标原件副本上改变交付次序，详见管理库 P3 的 request。J1 在同一进程加载两端 37 个测试，旧 Panda 依赖的 R01/a0/views.json 仅在导入时按旧路径提供。P3、W1、W2、J1 的实际参数、来源、退出码见管理库对应作业。未验证的算法收益、外部环境和真实跨本体自主性不由测试通过替代。
