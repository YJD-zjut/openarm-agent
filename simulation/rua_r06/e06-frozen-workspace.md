# [H] E06冻结工作区准备
Scientist，2026-12-26。下一S008迟到串行条件使用`/home/yjd/openarm_agent/sim_ws/hc/r06-e06-fixed/simulation`，git detached f834e6c2（原S007启动版本），不是当前含监视候选的共同开发HEAD。原E06.sh、无新监视工具、模型与相机配置继承。不要在S007写入时启动，使用原共享writer.lock。

只做源码与资产哈希核验，无新增模型或物理。git sparse-checkout排除可再取的结果副本，仅保留代码、协议和校准；独立runs，cross14与原pins引用的历史目录以精确符号链接只读复用，绝不把整个runs连到旧实例。pins()、R05W config、三项场景SHA及两条closure参考记录均通过。工作区初次缺TRANSFORMS.json，恢复对应冻结校准目录；再因历史inputs.json引用目录缺失失败，按固定清单链接后通过。未修改pins或绕过校验。

正式命令仍为该冻结工作区的 bash rua_r06/launch_signal.sh /home/yjd/openarm_agent/sim_ws/v10/benchmark/bin/python f834e6c2 S008（脚本严格要求完整HEAD，执行时传 git rev-parse HEAD 的完整值）。运行前核S007终态、锁与本区无旧S008标记，再执行一次。当前仅准备，未启动。新模型/物理结果不可提前填写。
