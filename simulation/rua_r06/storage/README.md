# [H] 2026-12-26磁盘回收
Scientist执行，Owner明确请求多腾空间。197GiB系统盘与全部研究目录共用，开始可用约0.84GiB，此前R06刚收束试次后最低约0.49GiB。家庭目录估算sim_ws106GiB、推理目录33GiB、候选4B/9B27GiB、Conda6.7GiB；du各目录单独计量可能重复计算硬链接，不能直接求和。

1. 当前工作区历史R05结果的固定Git二进制副本先逐blob核HEAD一致、远端已推，通过sparse-checkout排除可重新取得的tar.xz/npz/mp4/gif；原件runs未动。git-copies.json保留此前核对38项284318148字节。元数据和摘要保留，按需用git restore --ignore-skip-worktree-bits取回。此前约350MiB空间改善包含其它可恢复小副本，不把它当精确同一分母。
2. Conda原生clean --tarballs --index-cache，先dry-run，再成功执行，533下载归档共1076025337字节；安装包目录和所有已装环境未动。未执行force-pkgs-dirs或清环境。unused packages仅dry-run约1.9MB，无继续价值，未清。
3. offline18f内仅不可变*.whl缓存逐名称/长度/SHA256查重，在同文件系统原子以硬链接复用，556路径，最小回收1753105810字节（最终以wheel-dedup.json精确计数为准）。全部原路径与字节内容再校SHA一致，未碰安装环境或权重。今后若需修改wheel内容，应另写新文件再替换，不能原地编辑共享inode。

回收后df约3.5GiB可用，约增加2.6GiB。不删除唯一实验轨迹、原图、请求响应、模型、真机资料、Git历史或个人文件，不清当前推理缓存/tmp。新的实验仍需按实际磁盘增长安排，不能视这些空间足够长期规模化。完整原件尚有二副本缺口，不能因清理而假称已有备份。下一大幅治理应先做历史原件可核异地归档和可恢复副本清单，再按Owner授权处理，不能直接清runs。未改变R06能力或实验成绩。
