# EvoRUA 服务器部署准备审计 · 2026-12-14

## 版本范围

- 生产源码 https://github.com/YJD-zjut/openarm-agent ，分支 feature/rua-v0.18f。本地与远端核对均为 4bd0238c8df8e5aeef114bccf4e6c1eae64cb10f。生产区 git status --porcelain -uall 为空。未跟踪的实验数据与链接受忽略规则影响，干净工作区不等于数据完整。
- 部署采用同仓独立 deploy/evorua-server 分支，从上述基线派生。模块 deploy/server，使用完整部署提交建立不可变版本目录。具体部署 SHA 由交付回执及归档 version 文件记录。只对部署分支补充文档入口，不改原生产控制、模拟器与研究代码。
- 无需服务器访问私有 RUA-experiments。历史研究版本 5a66d3f3fe0602abbe249385e0ffda89e3020e9c 仅供团队追溯。部署范围是 V0.18-F 仿真与离线回放，非全部历史实验或在线模型推理。

## 实际缺口与处理

|项目|发现及处理|
|---|---|
|Git 资产|源码含场景配置和标定变换，未包含 OpenArm 仿真网格、冻结 URDF、双相机内参、LIBERO 资源与初态。外部 Git 和独立输入清单见 SERVER_ASSET_MANIFEST.md。|
|工作区|model.py 读取 OPENARM_SIM_ROOT 或 .external，后者原为指向 ../.. 的本地链接。使用 releases/完整SHA/prod、同层 env、v10/benchmark、v10/lcfg，满足 bridge11.py 和 transfer10.py 的固定相对路径。按版本生成 config.yaml，杜绝沿用桌面的绝对路径。stats17b.py 等使用相对 runs，运行器在 prod/simulation 启动。|
|入口|旧 setup.sh 会获取资产并依赖系统 Python 与 ROS 路径，sim 仅覆盖早期命令，smoke.py 写 /tmp，viewer/replay 使用 GLFW。新模块均绕开。backend.py 仅导入必要的项目源码。|
|推理|agent.py 固定本机 127.0.0.1:11439，paired18d.py 使用 rua18d.sock。桌面 Basalt v0.7.3、qwen4 别名、GPU 0、NVFP4 与 INT8 KV、live.json 32768 和 basalt.json 8192 不自动迁移。无服务调用，未改原端口。未来单独验收模型、模板、图像和工具契约。|
|GPU|不在脚本指定可用卡。要求单个获配数字 ID，与 EGL 枚举和 EGL_CUDA_DEVICE_NV 一致。只覆盖编号一致情形，不能替代调度器隔离。重映射、多个设备或不明授权应停止。V100S 推荐 FP32 参照和 FP16 混合精度，不用原生 BF16、FlashAttention 2/3 或 Blackwell 专用推理。训练环境不参与仿真物理计算。|
|权限|不读写共享 shell、Conda、SSH 或公共 base 配置。部署使用项目 HOME、独立临时目录及缓存、系统 CA、匿名直接 HTTPS。共享 UID 不保证隐私，禁止存个人凭据。项目根和输入必须为可信目录，不引入指向外部的链接。|

## 环境复现

openarm.lock 包含 24 个精确版本，来自原环境 22 个发行包与 v10/lib 的两个外置发行包。MuJoCo 3.17.0、NumPy 2.2.6、SciPy 1.15.3、opencv-python-headless 4.10.0.84、OMPL 2.0.3。libero.lock 包含 68 个精确版本，MuJoCo 3.2.7、NumPy 1.26.4、SciPy 1.15.3、opencv-python 4.11.0.86、robosuite 1.4.1、bddl 3.6.0、hf_libero 0.1.6。两份锁来自桌面兼容性报告并与隔离环境逐行复核，不含 venv 自带安装工具。

历史 hf_libero 声明 robosuite 1.4.0、bddl 1.0.1，实装不同，另缺 hydra-core、transformers、einops、thop、wandb。保留历史子集并记录 pip check 例外，只允许已知 hf_libero 项。新装遇到其他差异会停止。对未覆盖的训练模块不得沿用这个例外。现有训练环境 Python 3.10.22、PyTorch 2.2.2+cu121、NumPy 1.26.4 保持独立。无须安装旧 torchlib 2.6.0+cpu 来反序列化初态。

## 本地实测与尚未验收项

2026-12-14 台式机 Ubuntu 22.04.5、RTX 5060 Ti、驱动 580.196.07、Python 3.10.12。独立临时工作区，用已有环境副本和外置包模拟目标布局，测试时替换根路径，未改生产环境。不是 V100S 上的安装验证。

- 资产核验包含 58 个 OpenArm 文件和 585 个独立输入。两份残缺下载文件被严格检查拦截，排除副本后通过。实装包版本 24/24、68/68 一致。多卡列表拒绝测试通过。
- EGL 枚举 0 对应 CUDA 0，NVIDIA 无显示器渲染成功。OpenArm 两路 640×480 RGB 与深度有效，物理推进 0.001 秒。LIBERO 六个初态分别完成 10 步初始化与两路 384×384 RGB-D。逐帧数据不需要启动服务。
- 1810 历史 227 步复验在桌面逐步状态最大绝对差 0，判据分歧 0 步。复验使用冻结控制量，不计自主成功。阈值为逐步全状态最大绝对差 ≤1e-6 且成功谓词完全一致。不同平台漂移需先定位，不自动放宽。desktop-images.sha256 为 16 对 RGB/深度文件的编码哈希，编码或驱动差异需单独复核。
- 服务器信息均据使用者提供。未登录、安装或测试学校设备。本机直连 PyPI 元数据探测部分超时或重置，未验证所有发行包可从服务器下载。首装需验收 wheel、EGL 设备编号、图像与动态数值。离线测试通过之前，不开放自动批量操作。完整命令见 SERVER_DEPLOYMENT_GUIDE.md。
