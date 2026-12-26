# R06 开源技术复用决策（[Scientist][H/HC], 2026-12-26）

本文件把 `RUA-experiments/research/OPEN_SOURCE_REFERENCES.md` 中与当前未决项最相关的成熟实现映射到 R06。它不是新增工单，也不授权引入外部服务。

| R06问题 | 已有成熟参考 | 可复用边界 | EvoRUA仍必须独立验证 |
|---|---|---|---|
| 自动观测替换、陈旧帧 | Amazon Ora `851ec44` `ora/inference/streaming/session.py` | 最新自动帧替换、STALE/REPLACED 状态、Turn 边界 | 已派发动作、取消生效、执行完成、物理停稳与原始证据血缘 |
| 多时间尺度调度 | Robodive `86b6f09` `async_clocks.py` | 认知/视觉/控制时钟分离、真实时钟记录 | 不把频率或队列状态当作动作安全和物理效果 |
| 连续视觉/动作解耦 | PyRUA-Skydive `80838c8` | 采集线程、动作回执与视频时间记录分离 | 不宣称任意时刻抢占、Token 流注入或实时纠错 |
| 在线轨迹交接 | Robodive `86b6f09` `streaming_otg.py` | 承诺前缀、目标更新和提交窗口的结构参考 | 载荷接触、单写、保护、停稳和 unknown 隔离 |
| 接触与承载 | Contact Harness、MuJoCo、robosuite | 复用接触观测/仿真接口思路 | 本项目已有物理许可和评价契约，不导入外部阈值 |

## 决定

1. R06 不新写另一套 streaming runtime。现有 `rua_r06/stream.py`、`monitoring.py`、`signal.py` 继续作为最小实现。
2. 不把 Ora 的模型内状态、Robodive 的时钟或项目方宣传频率当作 EvoRUA 物理事实。
3. 后续需要动态 Duplex 时，优先做只读/Shadow 对照，先验证观测身份、动作发布、执行回执和真实物理效果，再考虑集成。
4. 任何外部代码复用前仍需核许可证、固定 commit、适配差异和真实测试结果。本轮没有复制第三方代码，也没有增加依赖。

## 当前证据边界

R06 已有 60 项本地回归和 D001/D002 运动监视见证，支持基础接线。它们尚不能证明自然任务中的动态干预收益、任意抢占或完整 Native Duplex。S03/S04/S05/S10/I01/I07 仍按阶段工作单开放。
