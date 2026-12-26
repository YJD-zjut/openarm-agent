# [H] 2026-12-26磁盘回收
Scientist执行，Owner明确请求多腾空间。197GiB系统盘与全部研究目录共用，开始可用约0.84GiB，此前R06刚收束试次后最低约0.49GiB。家庭目录估算sim_ws106GiB、推理目录33GiB、候选4B/9B27GiB、Conda6.7GiB；du各目录单独计量可能重复计算硬链接，不能直接求和。

1. 当前工作区历史R05结果的固定Git二进制副本先逐blob核HEAD一致、远端已推，通过sparse-checkout排除可重新取得的tar.xz/npz/mp4/gif；原件runs未动。git-copies.json保留此前核对38项284318148字节。元数据和摘要保留，按需用git restore --ignore-skip-worktree-bits取回。此前约350MiB空间改善包含其它可恢复小副本，不把它当精确同一分母。
2. Conda原生clean --tarballs --index-cache，先dry-run，再成功执行，533下载归档共1076025337字节；安装包目录和所有已装环境未动。未执行force-pkgs-dirs或清环境。unused packages仅dry-run约1.9MB，无继续价值，未清。
3. offline18f内仅不可变*.whl缓存逐名称/长度/SHA256查重，在同文件系统原子以硬链接复用，556路径，最小回收1753105810字节（最终以wheel-dedup.json精确计数为准）。全部原路径与字节内容再校SHA一致，未碰安装环境或权重。今后若需修改wheel内容，应另写新文件再替换，不能原地编辑共享inode。

回收后df约3.5GiB可用，约增加2.6GiB。不删除唯一实验轨迹、原图、请求响应、模型、真机资料、Git历史或个人文件，不清当前推理缓存/tmp。新的实验仍需按实际磁盘增长安排，不能视这些空间足够长期规模化。完整原件尚有二副本缺口，不能因清理而假称已有备份。下一大幅治理应先做历史原件可核异地归档和可恢复副本清单，再按Owner授权处理，不能直接清runs。未改变R06能力或实验成绩。

## 同日补充：历史工作区可恢复副本

Owner再次要求多腾空间。清理前实际剩余3.2GiB。仅处理r02-int、r04b-tasks、r04b-duplex、r05-timing四个未运行历史工作区，未处理当前R06与固定对照实例。先核各HEAD是当前已远端确认5761fed1的祖先，再逐文件核Git blob SHA1与原字节一致，仅对大于等于64KiB的已跟踪图片、压缩轨迹及二进制证据标skip-worktree并移除工作副本。5699文件，完整路径、原提交、blob及SHA256见git-copies-extra.json.gz。保留所有Git对象、原始runs、未跟踪文件、模型、环境及源码；不清历史、不强推。

首遍在下一工作区遇未跟踪文件时停止，r02-int已完成；随后明确只要求已跟踪文件无修改，保留所有未跟踪文件，继续后三个工作区。首遍清单依据清理前已核blob与保留Git对象重建SHA256；其余清单在删除前逐条落盘。不得把未跟踪文件当垃圾。首遍预扫描约1.391GiB，后三处按实际inode单链接估算2.469GiB，实际df由3.2增至7.0GiB，约再回收3.8GiB；运行实验持续写盘，因此不是精确静止差值。

恢复方式：在清单root执行`git restore --ignore-skip-worktree-bits --source=COMMIT -- PATH`，再`git update-index --no-skip-worktree PATH`。按需恢复；全量恢复会重新占空间。此举回收的是可恢复的Git展开副本，不是新增原档备份。当前R06S012仍active，未被中断。
