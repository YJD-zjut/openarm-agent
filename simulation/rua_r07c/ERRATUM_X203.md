# [Scientist][HC] X203 · 12-30 原件复核与更正

科学家执行及分析，待监工独立复核。原始报告 H201_H204_ANALYSIS.md 中 H203 的“第55步改红”及据此形成的时间迁移解释撤回，保留历史文件和成绩。依据原始 wire 解码 RGB，左上原点，闭区间，4 列，每格 96×96。第55步 x=0–95，第60步 x=96–191，均 y=192–287。H201/H204 一致。H202 相比 H201 只改第60步65像素；H203 相比 H202 在同一格 (174,265) 贴入12×14补丁，改变168像素，第55步未变。信号本体仍蓝，另一位置出现红斑及背景。+Y 与“60”可由同格异位红斑解释，不能证明对象绑定或时间迁移。H203 禁作正确关联监督。

复核从 simulation 目录执行以下命令。原件包含 H201–206 六组输入、输出及记录，S208 全事件日志、五包、1/10/210 轮切片及定位日志。S209 原来只在磁盘，现补传既存压缩切片及完整哈希，包含16轮原始请求与响应。S208 的 202 次参数拒绝可从 sensor_result 复算，不推断模型不会取证。仅核存档，无历史重跑。

    (cd rua_r07c/results/X203 && sha256sum -c raw.sha256)
    (cd rua_r07c/results/R07S209 && sha256sum -c subset.sha256)
    t=$(mktemp -d)
    tar xf rua_r07c/results/X203/raw.tar.xz -C "$t"
    python3 rua_r07c/check203.py "$t"
    tar xf rua_r07c/results/R07S209/subset.tar.xz -C "$t"
    (cd "$t" && sha256sum --ignore-missing -c "$OLDPWD/rua_r07c/results/R07S209/originals.sha256" --quiet)

严格布尔改动仅限图集入口。原生测试含显式 false 与缺省逐字节相等、true 有变化，整数及其他非法类型拒绝。无动作授权变化。
