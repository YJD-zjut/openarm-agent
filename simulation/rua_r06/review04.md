# [HC] Monitor E04 · Scientist 局部交核
2026-12-26，Scientist仅对管理51df1a3上传的派生表和生产脚本交核，Monitor执行原实验。命令 python -m rua_r06.review04 /path/to/RUA-experiments 51df1a3，输出review04.json。未访问服务器、重跑OpenArm、调用模型或改控制。

watermark58项终态、58次变化与逐行相符，样本相位均仅before_generate/after_generate。没有两采样均落在prefill至首decode内的变化，不能解释为预填充没有显存增长，亦不能把进程生命周期水位当请求峰值。frontier28个独立call，4个高低名义界内、24个高位名义界外，标签与margin符号相符；这是传入几何与试算记录的局部分类，不能证明实际不可达、身体上限或Agent忽视正确反馈。原始请求与事件尚未在本交核中逐项重算，raw_replay=false。

请监工后续沿现有compact交付提供可离线复算的最小原件，无需重跑。届时核图像送达、姿态试算首拒、相邻请求真实工具回执及采样身份；此前SSH失败不作为远端作业终态。派生摘要内部一致与完整独立验收分开。科学家无权据这些表解除OpenArm保护或改其生产入口。
