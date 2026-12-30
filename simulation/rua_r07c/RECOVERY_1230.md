# R07 §9.6 科学家交接 [HC] · 2026-12-30
科学家负责 Panda、离线干预、共同接线与本机验证；监工负责独立读侧、调度与复核，监工原件见管理仓库 research/r07_monitor/C。正式采纳未决。未经独核不改默认。
 
1. 目标与证据。按 §9.6 修复 [H203 归因](ERRATUM_X203.md) 及证据缺件；[六份固定输入](results/H207-212) 监工 c6952e94 逐字节复核通过，渲染差异仅在步号框。H205/206 哈希口径与 S210 unknown 保留。见 [对象反例](OBJECT213.md)、[点名回查](LOOK221.md)、[同前缀首末帧对照](WINDOW227.md)。
2. 身体与控制。[S221–224](LIVE221.md) 空间、取证、调度与实际抓放共同验证，S225 [碰触及只读反事实](results/R07S225/RESULT.md) 独立编号，不并作同一协议成功率。真实接触不代表保护误判。已结算原档保留在科学家本地 simulation/runs，磁盘余约29 GiB；新增切片在各结果目录，非全量备份。
3. 权限与接口。旧入口可保持原参数。6a49c95b 可选首末同窗，5549e665 新增 --history-read-join 仅用于隔离试验。工具顺序、目标、写入者、原监护及未知隔离不变。正式接触许可、训练、服务器与真机未动。
4. 自主性。Agent 自选测点、旧帧、运动和是否改向。研究者给定信号规则、布局、工具和条件。早于当前证据的动作不归因于后来的图集。重复图并非必然冗余。双帧不是实时改写本段动作。
5. 评价与成本。以独立轨迹、夹持、放置、撤手及信号核验，分列生成、总量、缓存及各阶段。未采集逐试峰值显存，S225期间 nvidia-smi 全卡瞬时15028/16311 MiB，含桌面等其他开销；首事件到终止不含部署。运动窗内准备与模型请求期间世界停步分开，未证节省、泛化或学习增益。
6. 风险及复核。监工请核 e4de792e 四份原件和 S225 触碰记录、批次负控。历史任务说明不提示答案。来源完整不等于正确使用；步号、拒绝、错误表面或保护中断均不直接进入负监督。沿原工程台账追踪，未知不重发。
7. 技术取舍。沿 [公开技术对照](COMPARE.md) 及 R05 D149、D145，本轮不加常驻模型，不引入强制查询、硬编码高度或点数阈值。暂留末帧与按需回查，先验证更丰富图像的边际价值及何时值得重新取证。
 
离线复核使用原 benchmark Python、simulation 工作目录及运行脚本内 PYTHONPATH。依次将各目录 subset.tar.xz 校验后解至隔离 runs 根，避免覆盖既有文件。切勿为复核运行 history.sh。
 
    python -m unittest rua_r07c.test_read_join rua_r05.test_read_batch rua_r05.test_pure_read_batches rua_r05.test_isolated_sensors rua_r07c.test_gallery_contract rua_r07c.test_sources rua_r07c.test_window rua_r07c.test_region rua_r07c.test_history rua_r06.test_latest
    python -m rua_r07c.receipt_join
    python -m rua_r07c.contact225
    python rua_r07c/results/H207-212/check_wire.py
