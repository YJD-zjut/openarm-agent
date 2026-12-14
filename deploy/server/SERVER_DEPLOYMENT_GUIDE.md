# 学校服务器操作指南

仅限 Ubuntu 22.04 x86_64 的无头仿真与离线复验。不启动模型、ROS、硬件或训练。账号共享，先确认目录属于本项目，同一 UID 没有强隔离。只用无凭据的公开 HTTPS，禁止粘贴令牌。以下均用 Bash。使用一次性子 shell 以避免改动原会话；退出后环境自动恢复。

## 1　首次获取代码

在服务器已有项目目录下执行。code 必须不存在。不要把桌面虚拟环境拷过来。首次建议用交付回执的完整部署 SHA，核对实际检出值。若不一致，先核查版本再执行脚本。

```bash
bash --noprofile --norc
set -euo pipefail
umask 077
export P=/data/vla/YJD_rua
cd "$P"
test "$(pwd -P)" = "$P"
mkdir -p home tmp input
export HOME="$P/home" TMPDIR="$P/tmp" XDG_CONFIG_HOME="$P/home/config" XDG_CACHE_HOME="$P/cache"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0
export GIT_SSL_CAINFO=/etc/ssl/certs/ca-certificates.crt
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY GIT_ASKPASS GIT_SSL_NO_VERIFY
git clone --single-branch --branch deploy/evorua-server https://github.com/YJD-zjut/openarm-agent.git "$P/code"
git -C "$P/code" rev-parse HEAD
```

## 2　传输 Git 外资产

另开台式机终端，输入学校允许的服务器主机名。可改用已有合规 SFTP 工具将两文件夹传到同一 input 目录。不要复制 SSH 配置或密钥，不要关闭主机校验。下例不写入 SSH 配置。

```bash
cd ~/桌面
read -r -p '学校主机名 ' HOST
scp -r EvoRUA-assets-18f EvoRUA-wheel-seed "robot@${HOST}:/data/vla/YJD_rua/input/"
```

## 3　创建固定版本并安装

回服务器刚才的子 shell，确认 HEAD 后执行。脚本使用训练环境的解释器创建全新 venv，绝不对训练前缀执行 install。服务器先要有正确的 CPython 3.10.22、venv、pip、Git、flock 和 EGL 运行库。

```bash
source "$P/code/deploy/server/isolate.sh"
REV=$(git -C "$P/code" rev-parse HEAD)
bash "$P/code/deploy/server/sync.sh" "$REV"
cd "$P/releases/$REV/prod/deploy/server"
"$T/bin/python" -I -m pip list --format=freeze > "$P/releases/$REV/train.before"
bash install.sh
"$T/bin/python" -I -m pip list --format=freeze > "$P/releases/$REV/train.after"
diff -u "$P/releases/$REV/train.before" "$P/releases/$REV/train.after"
cat "$P/releases/$REV/"{openarm,libero}.check
```

预期 OpenArm 依赖一致。仅 LIBERO 历史元数据例外见审计报告。任何额外差异先停止。下载失败保留日志与缓存，按锁版本补齐可信 wheel 后重试，不换镜像或放宽版本。已有 SHA256SUMS 的缓存不可手改。若训练解释器缺少 ensurepip，请管理员协助提供隔离引导方案。

## 4　单卡无头验收

必须已有一张获准使用的数字编号卡。保留作业分配值。若调度器未设置 CUDA_VISIBLE_DEVICES，仅在管理员明确分配单卡后按实际物理编号设置。禁止直接照搬桌面 0。UUID、列表或重映射无法对应时停止，请管理员确认。探测命令只枚举，未在所有卡上创建渲染器。

```bash
source ./activate.sh openarm
nvidia-smi --query-gpu=index,uuid,pci.bus_id,name,driver_version --format=csv
"$T/bin/python" -IB egl.py list
echo "${CUDA_VISIBLE_DEVICES:?缺少单卡分配}"
read -r -p '已核对分配的 EGL 编号 ' MUJOCO_EGL_DEVICE_ID
export MUJOCO_EGL_DEVICE_ID
"$T/bin/python" -IB egl.py
bash run.sh all
```

all 包含 smoke 和 replay。只做快速环境检查可用 bash run.sh smoke，重放单条历史轨迹可用 bash run.sh replay。每次先打印唯一结果目录；失败也保存日志。另开服务器 shell 时需重新设置 P、REV、进入相应 deploy/server 后激活。环境选择用 source ./activate.sh openarm 或 libero，训练解释器用 source ./activate.sh train，仅选择路径，不运行训练。显式绝对路径优先。

```bash
read -r -p '粘贴本次打印的结果目录 ' OUT
[[ "$OUT" == "$P/results/"* ]]
(cd "$OUT" && sha256sum -c SHA256SUMS --quiet && cat exit-code && tail -40 run.log)
```

0 为运行检查通过；图像哈希差异仍须复核。退出码非零或缺少归档均不可判通过。目录包含环境、锁、提交、轮子哈希、时间、RGB、米制深度、逐步最大误差与判据分歧记录。只归档本次验证证据。独立原始参考留在 input。不要把带状态的评价文件发给 Agent。

## 5　长期更新与切换

先退出已有激活 shell。在服务器新 Bash 子 shell 中操作。同步脚本 fetch 公开分支，按完整 SHA 创建独立 worktree，既不 pull 覆盖旧版本，也不改变正在运行的任务。只允许部署分支上含本模块的版本。

```bash
set -euo pipefail
P=/data/vla/YJD_rua
source "$P/code/deploy/server/isolate.sh"
git ls-remote https://github.com/YJD-zjut/openarm-agent.git refs/heads/deploy/evorua-server
read -r -p '输入已审核的完整部署 SHA ' REV
bash "$P/code/deploy/server/sync.sh" "$REV"
cd "$P/releases/$REV/prod/deploy/server"
bash install.sh
```

重新按第 4 步验收。回退只需进入旧 SHA 的目录并重新激活。不要原地切换已安装版本。每个版本有独立环境与资产副本，轮子缓存按锁共享。并行实验应各自分配 GPU 与输出，当前只开放离线验收入口，不开放未经批准的 VLM 服务或任意真机命令。
