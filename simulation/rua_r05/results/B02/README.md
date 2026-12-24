# R05-B02 [HC] A17 原件回放、历史复查与下一决定

Scientist 本机实现、执行、复算，原 A17/B03 为 Monitor；Monitor 待独核 B02，Advisor/Owner 待评。12月24日 10:11 +08 接手。隔离研究入口 c3be2d3f，默认关闭，SimpleRelocate 可显式 --snapshot-context。只改变送模副本；不自动重发、不取消新取图、不更换任务或工具、不替模型决定下一步。B01 的独立 preview 入口并未在 A17 回放中加工具。

## 逐项核对

管理 92135e0 的 research/r05_monitor/M05-POST17/raw.tar.xz，258件，SHA256 3cb32fe40f13057a5b67e9d84ef0f0c133656143d81dd935b6136641d76fc977。第0–42号原请求用原生 Processor 逐一重建。0–41 的模板、图数、prompt 长度与原服务一致。42 原服务失败，无完整生成；82739 是重建值且与另两服务实收一致。replay.json 的 raw/projected 是解析后 UTF-8 JSON（ensure_ascii=False、默认分隔符）哈希，不混同原文件哈希。

- 第15–41号回复连续27次取图，8.876 s、操作号3。D415 的27份 PNG 互异，相对首帧最多81个像素不同，单通道差最多1；D435 像素相同。不能称所有图片相同，更不能判断微差都无价值。原双图未裁剪。归档不含全部深度原数组，未声称深度逐像素等价。
- 仅对连续同刻同操作、回执链相连、测量相同、重复文字且可 review_snapshot 的仿真记录保留首末及中间 ID、差异摘要。少于三次无中间项可省。每轮最新原图照送，主动复查、其他操作均打断分组。历史保持完整；中间帧在后续请求中需按 ID 调回，可能增加复查负担。索引仍随次数增长，不消灭所有长上下文。若出现仅中间帧关键，须对瞬态可见性独立复验，不推到连续动态真实流。
- 第42号从60图82739变10图36033，16–42 输入量合计1564902→960156，按历史行动不变复算；不是实际节省账单。原始0–17未变。真实0.450→8.876 s跨动作帧保留。27对原图经原有 review_snapshot 和 SelfWorld 回看，54/54像素一致，历史无动作权。启用与关闭分别在 study.run 从15到42回灌27份原回复、原回执和PNG，28个请求逐一与各自哈希比对，保留终端 service_exception 和完整历史。重放响应不代表模型接受替换输入后的决定。另构造缺复查工具、坏链、异文、未知、同刻换图、后时刻、历史回看及送达异常；均为离线接口检查。早期缺快照夹具缺少完整保护状态，故缺ID负控只测 SnapshotArchive 本身。
- 本机原生入口为 openarm-agent 2e56694e deploy/server/native21.py，SHA256 a7acc5c379a94d45cfd19d794d47aafebae2ab1b17d510d0c1d8caa2c75fc858；Torch 2.6.0+cpu、Transformers 5.3.0、Qwen3.5-4B 851bf6e8，复用现有 PyTorch SDPA 和 Monitor 的原核委托，未更改安装环境。请求中 qwen4 是兼容别名。B178 b3d415e0 原 CPU BF16 注意力申请 83096133696 字节失败，B179/180 依约未启动；B181 2f302e36 与 B182 1ec62155 的 FP32 进程先后触达 25 GiB 隔离上限。不是 A17 服务器 GPU OOM 复现。B183 c8b6f26a 按层转换线性层和嵌入权重，非线性层直接展开，模型缓冲区精度未逐值对证；不能推定不同后端数值等价。四次请求同一哈希、同一10图36033输入，均未接机器人，无积分、无训练。独立编号及配置见 protocol.md。

## 零生成复算

从 simulation 下执行，A17 指向上述原包，依赖原本机 v19a、s9c 和 s9-local/4B。复查勿启动 probe、cpu、bounded、mapped 的生成入口。

    set -eo pipefail
    o=rua_r05/results/B02
    bash "$o/local.sh" "$o/replay.py" "$A17" | cmp - "$o/replay.json"
    bash rua_r05/results/B05/regress.sh "$(dirname "$(dirname "$A17")")"
