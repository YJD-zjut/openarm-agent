# S9-B 单卡兼容性闸门

仅用于独立工作区。沿用管理中心 S9-A 的模型选择，先通过原 s9.sh 单卡推理，再做本探针。服务器需要项目根目录下的 envs/vlm-s9 和 models/Qwen3.5-4B 或 models/Qwen3.5-9B；原训练环境不可修改。校验全部文件与分片 SHA256，许可和服务器依赖另行确认。共享账号须事先获得单卡分配，不持久化凭据。

在干净 release 的 deploy/server 目录运行。以下命令不会配置环境或下载权重。

```bash
(
set -eu
read -rp '已分配物理卡号 ' card
[[ "$card" =~ ^[0-3]$ && ( -z ${CUDA_VISIBLE_DEVICES:-} || "$CUDA_VISIBLE_DEVICES" == "$card" ) ]]
export CUDA_VISIBLE_DEVICES="$card"
bash s9.sh 4B
bash s9_train.sh 4B
)
```

4B 验收后另用 9B 替换两个 4B。失败保留日志，不自动换卡。采用锁定的两张 1810 图片、原生无思考模板和单个可程序核对的数字标签，仅验证接口。末层语言自注意力 q/v LoRA r4，AdamW lr 1e-4 一步，独立进程同硬件重载比较全词表最后位置 logits。梯度或权重变化为零、非有限值或重载不一致均保留失败。未证明能力收益。台式机 CPU BF16 与服务器 FP16 分开报告，后者要求独立验证 CUDA wheel、混合层回退、显存与稳定性。CPU 端不能替代 SM70。
