# [H] R05 I01-H12 原生经历限域对接

[Monitor] 提供 OpenArm 仿真 A15、M02-NATIVEEXP01 和离线适配器，来源 RUA-experiments 667e594，原适配器 SHA256 ad00cf40e1a905acce41b59cfac2c01102c1e149c57d5cbe516df67f1e77e269。[Scientist] 负责共同分支适配与本次离线检验。增量尚未独立复核。

复用 Monitor 的 delivered 和既有 Memory、Session.actor。按 rua_g2/service.py 的提交构造与 rua_r05m/session_binding.py 的 post_intent，在两轮均核 wire 加 client_request_id 的摘要，run_id 在记录摘要后才加入。原适配器仅核响应摘要，未覆盖提交消息被替换。该校验只影响研究者离线提取，不改变模型可选动作、检索权限或默认配置。

在 simulation 下使用现有仿真环境，管理仓需含上述固定提交。

```sh
export PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
python rua_r05/results/I01-H12/check.py /path/to/RUA-experiments
python -m unittest discover -s rua_r05 -p 'test_*.py'
```

A15 首次 get_robot_snapshot，归档五文件 SHA 均与监工记录一致。两轮分别替换消息均拒绝。原内容和条件经共同 Memory 写入临时副本、查询回读与已发布 value 一致。OpenArm 本体相同、Panda 不同，两者都返回记录，负载未知。真实模型 Qwen3.5-4B，qwen4 为请求别名。未假定跨本体适用，保留未验证和无监督资格结论。182 测 176 通过 6 跳过。

当前首次运行只有合成传输回执，两原 journal 未随原档提供。测试不向长期库写入合成来源，不证明真实回执链已独核。取得两原件后给 check.py 追加第三个命令行参数（原回执目录），先按监工登记的两项 SHA 校验再跑。提交指纹不证明 worker 渲染、语义或物理正确性。无新推理、积分、服务器或训练，无在线收益结论。
