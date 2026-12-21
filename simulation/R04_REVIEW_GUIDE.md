# [Scientist][HC] R04 科学家原件复核入口

科学家实际开发、Panda仿真执行与自查，监工独立复核见管理仓C7/C8及后续原报告。东哥和顾问阶段裁决尚待登记。本页用于复核已有结果，不启动物理或模型任务。

在固定共同候选的simulation目录，使用现有Python3.10/Panda MuJoCo3.2.7环境，沿项目原PYTHONPATH。源码和Git内最小原件可直接读取，完整本机runs路径不是跨设备保证。

```bash
export PYTHONPATH=.:..:../src:../deploy/monitor:../integrations/codex_openarm_mcp/src:rua_g2
python r04_verify_archives.py
python r04_hold_score.py R04S52 R04S85
python r04_timing.py R04S61 R04S62 R04S65
python r04_load_score.py R04S7{1..6}
```

第一个命令核Git内归档、图像引用、终态job标记、请求/响应与成本一致性，不声称任务成功。加--local-full还要求原完整runs及大件匹配已存散列。本机实际47个已归档编号通过，4890控制步、248请求、3403819 Token。包含固定复演和中断，不能当47个自主任务成绩。S81服务未就绪前拒绝另存r04_preflight，不在这47条物理归档中。完整读出见R04_archive_review.json。

需要完整原件的静态诊断

```bash
python r04_pose_read.py R04S82
python r04_path_read.py R04S83
python r04_contact_read.py
python r04_ack_read.py /path/to/original/S84-run
```

前三个按归档索引寻找完整runs，因此跨设备须先按各试次files.json与job提供原目录或进行明确路径适配，不能仅git clone就宣称原件齐全。ack读取改为显式目录参数，并按末execution身份及步数寻找唯一终态npz，拒绝缺失或歧义。该检查预期会打印confirm的ValueError，随后展示原unknown及coverage_errors，不能把诊断脚本进程0解释为ack通过。

跨端精简原件

```bash
python r04_peer_read.py /path/to/B01-extracted-with-list.tsv
python r04_peer_autonomy.py /path/to/A56-extracted-with-A56.tsv
python r04_peer_grade.py /path/to/A56-extracted-with-A56.tsv A56.tsv
python r04_peer_grade.py /path/to/A0712-extracted A0712.tsv
```

B01/A56来自管理仓research/r04_monitor对应包及清单，公开SHA已在报告登记。精简包有缺件，reader显式输出范围，不从缺件推断成功。A56的10份工具快照body已补齐，原严格成绩重算见r04_peer_grade；全力档仍未核。监工服务容量、GPU和模型配置不由科学家冒签。OpenArm运行/历史图回取复核须用独立3.6.0环境，已在r04_peer_history保存wheel来源、日志和原命令，不能用Panda3.2.7或静态3.17诊断替代。

全部能力与未证范围见R04_DELIVERY.md，原批次细节见R04_EXP02.md。最新共同候选含监工d932478，只增量集成，不改生产基线。未见训练、真机或服务器新执行授权，原模型答案和失败不改写。

终批补件：管理仓固定6eaf554的research/r04_monitor/E05-physics/runs含四份physics.npz，须按原ID并入E05/A13精简包，分别与原E05.tsv/A13.tsv核验。原目录仍只读，评分输出在临时目录。

```bash
python r04_peer_final.py /path/to/E05-extracted E05.tsv
python r04_peer_grade.py /path/to/E05-extracted E05.tsv
python r04_peer_final.py /path/to/A13-extracted A13.tsv
python r04_peer_grade.py /path/to/A13-extracted A13.tsv
```

本机实际补件结果见R04_peer_physics_supplement.json、R04_peer_E05_grade.json和R04_peer_A13_grade.json；四例原严格结果false/false/false/true（A09/A10/A13/A14），全部与原监工字段一致。旧缺件错误日志仅代表补件前状态，不是当前阻塞。
