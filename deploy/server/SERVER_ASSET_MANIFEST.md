# V0.18-F 服务器资产清单

代码从 Git 获取。另传两个目录，保留目录名，不上传到公开仓库。以本目录的哈希清单为准，不能仅靠文件数量。所有输入仅限已授权的组内使用。

|来源|服务器位置|内容与校验|
|---|---|---|
|YJD-zjut/openarm-agent|每版工作树 prod|仿真源码、src、integrations、docs/v25_calibration/TRANSFORMS.json、config/scene/measured_20261130.json。按完整 Git SHA 检出。|
|enactic/openarm_mujoco|每版 assets/v1|安装时直接从 GitHub 获取 e7deadedb4efab16f7ae9dae0261bcefc726ae6e。58 个文件，含 MJCF 与网格，见 openarm-v1.sha256。|
|EvoRUA-assets-18f|项目 input 下，约 171 MiB|585 个文件，见 assets.sha256。包括下列五类。|
|EvoRUA-wheel-seed|项目 input 下，约 3.7 MiB|4 个历史构建 wheel，见 seed.sha256。仅适用本次 Linux x86_64 CPython 3.10。|

1. stock.urdf 来自桌面冻结工件，历史描述版本 e1e52ce9853650346c0ce047dd371a7fefcbf284。运行无需 ROS 或重建 URDF。
2. simulation/intrinsics.json 是被 Git 忽略的双相机实测参数。缺失会静默使用默认值。
3. simulation/runs/cross14/1810–1815 共 24 文件，每组含 states.npy、task.bddl、source.json、cameras.json。布丁入篮 12/13、橙汁入篮 23/24、奶油奶酪放碗 34/35。已抽取初态，历史 worker 读索引 0。
4. libero/assets 173 文件、bddl_files 135 文件、init_files 250 文件。来自实际 hf_libero 目录和按需补齐的资源，历史 lerobot/libero-assets 修订 0b3ea86be5fe169d0fd036ae63d1070ec09e90f6。排除两份多余 .part 文件，完整对应文件均存在。不能由此推断覆盖全榜。
5. reference/P.jsonl 为冻结布丁入篮 227 步独立复验记录。含状态与判据，仅供离线验证器。禁止进入模型输入、动作生成或未经审查的训练集。

wheel 种子来自本机历史构建缓存，分别是 gym、bddl、evdev、urdf_parser_py。逐项比对 wheel 内 Python 文件与扩展模块和实装内容，均一致。首装其余包从官方 PyPI 取精确版本，生成本地 wheel 哈希；这不是首次下载前的供应链签名。不要把缓存或数据目录提交到公开 Git。

如需在原台式机重新导出主要资产，以下命令需要全新的目标目录。四个 wheel 已独立放在桌面，无法从源码清单还原二进制。

```bash
cd ~/openarm_agent/sim_ws
/usr/bin/python3 -IB server-dev/deploy/server/assets.py export "$PWD" "$HOME/桌面/EvoRUA-assets-18f-recheck"
```

不包含真机控制服务、历史 API 记录、授权凭据、模型、旧版全部初态或完整实验仓库。V11、V12、V17 和更早的实验有额外依赖，复现前另做清单。
