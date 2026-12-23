# R05 I00/I01 [H] 旧回归重建与历史索引修复

[Scientist] 本地实现、执行及记录，待 Monitor 限域独核。输入 dde8f8d6，历史对照 b2a069ba。旧实验、测试和日志均未改写。

## 依据

原 R04B_REPORT 第119行和 r04b_checks/reg113.log 证实为 94+19，未列逐项命令。按 R04A_REPORT 第120行取明确的86项命令，接入 r04a_scope_test 三项和 351809f6 的 r04b_test 五项，对应 reg89 与 reg94。351809f6 至 3ac4ecad 新增六个顶层测试模块共19项，另一个 optical_test 是仿真开发入口，未执行。b2a069ba 到 dde8f8d6 未改动这些测试源。当前重建用例 ID 和次序见 final.log，不能保证未登记的历史排列完全相同。

## 观察及修改

first.log 为首轮缺件七错误（含一组初始化失败）及一断言失败。before.log 补档后仍缺 G2S41，历史索引断言仍失败。fixtures.py 从固定 Git 读取11份原件，另由本地旧工作树 cross14/3502 按 r02_family.PINS 核四文件，缺件才恢复，不覆盖差异。复现首次使用的旧工作树为 ../../r02/simulation/runs/cross14/3502。前置依赖沿用 ../I01-legacy-fixtures。系统无裸 python 别名，使用原 benchmark 解释器。

D158 按实际工具集取消虚假的 recall 提示时，同时移除了原本合法的索引范围。旧 test_history 不含 tools，实收仅最后索引，断言缺失 2 through 2。现在无 recall 时也保留非空原消息区间，不广告缺失工具，不暗示每条可读。保留已有 recall 能力提示、历史过期声明及当前图像。新增无工具能力时非空和空区间对照。未改运动入口、任务、阈值或预算。不能据此推断旧模型曾因该处失败。

## 复现

simulation 下使用现有 benchmark Python 环境执行以下命令，第三条为当前套件。

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
python3 rua_r05/results/I01-R04/fixtures.py /path/to/cross14/3502
python3 rua_r05/results/I01-R04/regress.py
python3 -m unittest discover -s rua_r05 -p 'test_*.py'
```

最终旧94+19全部通过，无跳过。当前183项177过6原跳过。旧回归主进程禁 mj_step，桥测试仅本机临时 stub。无新模型生成、积分、训练、真机或服务器。限接口回归，不等于行为收益、所有旧实验重现或整轮验收。
