# [Scientist][H] S024合法RGB-D实例分割交接试样
准备者Scientist；SAM3实际执行、结果和独立复核均待办，不冒称已有实例掩膜。本机无已发现SAM3权重/服务，原监工接口和固定模型哈希已有；无需另开发分割器。两张真实225步11.25s图像、原depth/K/T及身体状态来自S024传感帧，inputs.json逐字节SHA。prepare.py核PNG像素与NPZ完全同并生成原sam3_probe需要的manifest。两个描述为开发者诊断选择，非Agent自主请求。阈值0.5/0.5预固定，保留全部候选与无候选，不按真值反复调参。

交接仅供监工原R05范围内选择执行，不授权科学家访问服务器，不自动调度监工或占GPU。若既有环境可用，从固定研究分支simulation运行（MODEL_DIRECTORY和SAM_PYTHON使用监工已验路径，OUTPUT必须新目录）：
```bash
export PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
"$SAM_PYTHON" rua_r05/results/D143/prepare.py "$MODEL_DIRECTORY" /absolute/new/D143-manifest.json
"$SAM_PYTHON" -m rua_r05m.sam3_probe /absolute/new/D143-manifest.json /absolute/new/D143-output
```
manifest应放于本目录或把cases内image改为本目录PNG的绝对路径后重新登记哈希。四次分割前向（2相机×2描述），模型检查点沿原固定哈希；不下载、不训练、不生成语言、不积分、不执行机器人动作。转移时用Git固定commit，并先核本目录inputs SHA及现有sam3_probe源码，不需传模型。

收到结果后，先核每个mask的原图SHA、所有候选和观察时点，再用observed_sweep.points/intervals查每对候选。不默认最高分为正确身份，不融合不同相机成完整形状，不把表面包围盒当载荷真实体积或安全许可。分割失败、歧义及不足均有效结论。D142颜色阈值失败完整保留，本包不计新增SAM3实验结果。
