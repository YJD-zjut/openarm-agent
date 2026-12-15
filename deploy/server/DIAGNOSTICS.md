# robot-04 独立复验

保留 b0836c03 原工作区和原环境。诊断工作区仅提供新检查脚本和 16 张经 desktop-images.sha256 验证的台式机 RGB。通过 Git HTTPS 获取代码，运行阶段无需安装或联网。

单卡数字选择器须与管理员分配的 nvidia-smi 编号及 EGL 序号一致（锁定版 robosuite 对两个变量另有约束）。仅允许 CUDA 逻辑 0，核对 PCI 和活动 EGL display。遇到排序不一致即停止。环境变量不是共享账号的安全隔离机制。

smoke-rgb.json 对旧烟测比较解码后 RGB，像素单位 0–255，SSIM 为各通道 11×11 高斯窗 σ=1.5 有效区域均值，bbox 为闭区间 xyxy。diff 为绝对差放大16倍。两次重放各输出 rgb.json。图像差异既可能来自状态也可能来自渲染，需同状态渲染及同模型配对判断才能进一步归因。

每次 trace.json 给出首个越界步和各分量峰值，states.jsonl 按1起始，保存原状态、逐分量相对台式机的有符号差、命令、判据和步末接触。repeat.txt 给出重复性及越界、峰值邻域。四元数分量差不是旋转角。场景组含所有非机器人关节。接触只采集控制步末，无法排除步内瞬态，不能由时间重合证明因果。原 1e-6 判断保持不变，两次均完成仍可能退出1。以 run.log 区分阈值失败与基础设施异常。

后续先在获准单卡上以1、2、4独立进程复验固定种子，记录实际吞吐、P95、显存和复位失败，再评估扩展。V100S 先用兼容 FP16 的小模型和普通注意力做独立输入回放，核验原生 processor、显存、延迟和输出；不搬 NVFP4。再接完整 Agent，固定版本、状态和预算，分别记录动作分歧、官方判据与严格效果。评价真值单独保管，按初态和物理分支划分训练与测试，经验按证据范围审核后再入库。以上未在服务器执行。

## robot-04 直接执行

仅适用于已安装 b0836c03 的主机。已有仓库自动增量拉取，缺少仓库时自动克隆。固定运行诊断代码 20a7a21c。

```bash
(
set -euo pipefail
P=/data/vla/YJD_rua
base=b0836c03ace87745a5d9142bfeba4fe4d8fe3027
rev=20a7a21c81b65c531a577c67d1092ba0a5f0a58e
source "$P/releases/$base/prod/deploy/server/isolate.sh"
url=https://github.com/YJD-zjut/openarm-agent.git
branch=deploy/evorua-diagnostics
if [[ ! -e "$P/code" ]]; then
  git clone --no-tags --single-branch --branch "$branch" "$url" "$P/code"
else
  git -C "$P/code" fetch --no-tags "$url" "refs/heads/$branch"
fi
cd "$P/code"
test "$(git rev-parse "$rev^")" = "$base"
dest="$P/releases/$rev/prod"
if [[ ! -e "$dest" ]]; then
  mkdir -p "$P/releases/$rev"
  git worktree add --detach "$dest" "$rev"
fi
test "$(git -C "$dest" rev-parse HEAD)" = "$rev"
read -rp '管理员分配的单卡物理编号: ' gpu
[[ "$gpu" =~ ^[0-3]$ ]]
[[ -z ${CUDA_VISIBLE_DEVICES:-} || "$CUDA_VISIBLE_DEVICES" == "$gpu" ]]
export CUDA_VISIBLE_DEVICES="$gpu" MUJOCO_EGL_DEVICE_ID="$gpu"
bash "$dest/deploy/server/diagnose.sh"
)
```

脚本首先打印新结果目录。结束后粘贴该目录检查，即使退出1也请保留。

```bash
(
set -e
read -rp '结果目录: ' out
[[ "$out" == /data/vla/YJD_rua/results/*-diagnosis-* ]]
cd "$out"
sha256sum -c --quiet SHA256SUMS
cat exit-code
tail -20 run.log
cat repeat.txt 1/trace.json smoke-rgb.json
)
```

回滚只需停止使用诊断入口，原 b0836c03 工作区和环境始终保留。不要运行 install.sh。原版设备校验缺陷仍存在，禁止绕过。
