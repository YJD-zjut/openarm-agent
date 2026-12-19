# [Scientist][HC] CLOSE-M2 最小原件补交
科学家提供原件，供监工独立复核；不代签。2026-12-19，北京时间。

请求的G2S03/04/05/09/24/25/26及43使用同一actual.xml SHA，前七项0.npz字节相同，43的0.npz多一项本体上界回执，分别保留原字节。全部XML文件依赖共82项，原始91,003,286字节；连同原XML和两份NPZ，按SHA256去重85个blob、压缩37,375,113字节。未重复上传环境、模型权重或完整轨迹，不含个人凭据。存放r03c_data/G2-close-assets，manifest.json同时记录原文件、压缩文件SHA和大小；原run/files.json已逐项核对XML与0.npz哈希。

## 获取与复算
通过Git同步本次共同候选，在独立worktree的simulation运行，解释器须为原Panda MuJoCo 3.2.7及已有NumPy等依赖环境。

    export EVORUA_VERIFY_PYTHON=/你的原Panda环境/bin/python
    "$EVORUA_VERIFY_PYTHON" r03g2_close_assets.py restore /你的隔离目录/g2-fk
    export EVORUA_RAW_ROOT=/你的隔离目录/g2-fk
    ./r03g2_verify.sh

restore不新增物理积分或模型调用，逐blob验SHA，保留actual.source.xml和原0.npz；为解决台式机绝对路径差异，仅重写XML的file属性，派生actual.xml另记SHA及逐run FK-RESTORE.json。原XML不改。编译后核qpos0、身体惯性、关节、碰撞几何、网格及驱动范围等数值数组签名。目标路径有不同内容时拒绝覆盖。完整恢复流程已在科学家独立目录验证，r03g2_limits.py通过。

这是FK/几何最小原件，不是完整raw episode镜像，不能把重定位后的XML字节当原XML，也不能用此目录重跑资源归档或原始整轨迹原件检查。r03c_data中的原扫描、回执和评分另依原manifest核对。模型数值签名一致不代替跨硬件长轨迹复现。

FM-01的原ledger、A07截图1256a3e134ae47b797e5c31179b5479e及其深度/标定，在科学家本机检索未找到，不构造替代账。本机当前能复核的是服务/协议、数值逻辑及独立新见证，FM-01原件仍请监工提供其已持有的合法最小归档、SHA和索引。
