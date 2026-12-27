# R07-B [HC] 取舍依据与交叉核查

固定候选 9732d2b5，无新增依赖、权重、外部推理或第三方代码复制。2026-12-27 科学家只读上游，对应开放库 §4/5/7.2/7.3/7.6–8；以下为源码机制比较，非外部成绩复现。

- [Robodive grounding/contact](https://github.com/OpenDCAI/Robodive/blob/86b6f09d9f0fffb895a50785054b2e6a49805a0c/src/prompts.py#L151-L170) 把参考系、夹指、载荷与净空联系起来。根许可未确认，只参考思想。不移植其对称姿态、方向、抓取经验或硬编码裕量。本端读 r02e_hand 编译碰撞体包络、r01_a11 当前 RGB-D 点，经条件匹配投影到共享世界 Z。不把可见点当中心、顶面或物体高度。
- [RobotEra Fast-RUA](https://github.com/roboterax/Fast-RUA/blob/76cde4285fe89b47512dc12028fde914704b1dfa/harness/src/rua_harness/benches/libero/geometry.py#L5-L31) 的 geometry_prompt 分相机、夹具和 flange→TCP，vision/depth.py 另处理深度。适配身体关系的数值供给，继续用本机实测深度，避免引入另一套标定。与 [ORA](https://github.com/fast-rua/ORA/tree/ccd1801ebec262ad5764af163519c14260c943a4) 和 [making-rua-fast](https://github.com/fast-rua/making-rua-fast/blob/1162e7deb6f377b42fee837567d9fdea63e5defd/robot/kernel.py#L744-L752) 分开比较。后者区分队列预计终点、动作发送、实测回执。已有 preview_move、execute_plan 和直接 move，暂不新增代码执行器。上述按参考库 Apache-2.0 范围参考，资产、依赖另核。
- [RoLT codec](https://github.com/facebookresearch/RoLT/blob/01bc778910103ceccb321860d2b03fd15411bbc3/rolt/libero/plan_codec.py#L76-L83) 相对起始位置和旋转，以前一指令目标生成 OSC 增量。CC BY-NC，未复制。我们的 world_delta 明确相对当前测得的 TCP，米制；不能混用前一指令端点、快照局部轴或绝对目标。[SpaVLA 参考推理](https://github.com/blinleaf/SpaVLA/blob/7260dc4129a7cb4bf913099116090a31889802ce/model/Qwen3-VL/qwen-vl-finetune/qwenvl/eval/spatial_answer_action.py) 先生成回答再重建上下文，动作需按训练本体反归一化。Apache-2.0。沿用可核查的空间判断→专业执行分工，不另加必答阶段，不将它当无训练可插拔策略。
- [SAM3](https://github.com/facebookresearch/sam3/blob/8a0d491a3db545df8ef4a72893a01dbb5de8a33d/sam3/model/sam3_image_processor.py#L114-L155) 文本与几何条件可产掩膜（SAM License），本轮关心接触高度和参考系。掩膜不能证明夹持或桌面支撑，颜色简单布局不值得叠加模型。若多次选错实例，优先核实例绑定与物体边界，再考虑已有 SAM3/CLIPSeg，不能据本轮排除其价值。
- [Amazon Ora](https://github.com/amazon-far/Ora/blob/851ec44c128d8507c576c1036290cf78af5b2fad/ora/inference/streaming/session.py#L79-L110) 自动观测与显式答复区别处理（Apache-2.0）。沿用 R07-A 的按消费者核对和监工地址增量，不将单槽模拟说成持续并行推理。

## 原件互核

传入管理仓 fdebf039 的 research/r07_monitor、同版 research/r06_monitor/R06-B/M05-R06BPLACE1/evidence.tar.xz 两个参数执行 cross.py。W1 214 项中可取 84 项逐个核对。缺少原始 contacts.json、physics.npz 两件用其登记哈希核 BPLACE1 同名原件，1734 样本。证明归档可复核的一致性，无法证明两次独立来源，12 次合成答复不算自主。独立聚合 A 的主旁 87 请求、1,333,620 Token、436 步、10900 扫描。405 个 sample 和30个共享来源回执位置值只对应每步第24个预积分样本（相距4 ms），不能推定相机曝光延迟。用中心高度两倍减最低点、减指垫外球半径复核四段闭爪，原件一致。见 cross.txt。H1 离线按监工 a1881ffa 复跑 86 个主请求投影并 cmp 管理仓 574e603 的 addresses.json 一致，仅 C14–16 改变。
