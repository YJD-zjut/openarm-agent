# [HC] R06S001 · 连续自主搬放与末操作未知
科学家设计、执行、离线复算。监工仅独核四轮 CAP-006 解析，完整结果待独核。2026-12-24 台式运行 75cb960c，R05W，Qwen4 Low；12-26 复查。第27轮首目标自主终答，黄盒双指离桌最大提离85.3 mm，提离后净 Y -66.5 mm，桌面无指支撑尾段1.628 s，撤手117.3 mm。第二目标结束时首目标相对交接时位置漂移0（仿真记录）。第二目标未获完整成功。130次请求共2522973 token，缓存657970，新输入1713744，生成151259。独立被动队列127帧，前38动作内126帧，其中85帧为非积压且回执前接收，未证明被模型使用。
 
蓝块 /1017 开爪后已满足位移，至下一次闭爪前仍在桌面无指接触，但撤手仅3.2 mm。/1508、/2019 开爪后又各自闭爪，累计三个重新夹持窗口。behavior.json 的 measured_to_here 是从当前目标起累计至再次闭爪前，非单次搬运量；released 字段为开爪命令 ID，不证明释放成功。多次重复不可仅归因于模型、上下文、工具误拒或位移不确定中的任一因素。
 
第39次动作 /2364 采用 hand_or_table。第6控制步子样本9–13 支撑连续性丢失，首报32.366 s，桌面链接为空，单指仍有接触，几何净空约0.225 mm；32.376 s 再现桌面接触。后端 unknown，前端 unverified_ack，独立锁定，未再派发。既不能据末帧补签安全，也不能把短暂脱离判为掉落。终答用第645步历史帧推断仍夹持并建议开爪，晚于该帧的后端记录已到648步，末样本无指接触。观察时效与未知执行必须分开。无撤手、无再次执行、不作为负监督，保护策略未改。
 
完整原件在科学家 simulation/runs/5f4ed20eb09d4e669b10cbb7233dca99 及清单所列旁路路径。475项，276项打包，另附645原帧。原通用对账拒绝缺失边界，保留 initial-error.log。check_episodes 在 unknown 无 body 处 KeyError，未输出有效结果。专用只读复算保留真终态，只对前缀核授权回执，后缀单列。无完整二副本声明。解包276项逐项复核 SHA 通过。simulation 下执行（同原 PYTHONPATH）：

```bash
set -eo pipefail
o=rua_r06/results/R06S001
d=$(mktemp -d)
(cd "$o"; sha256sum -c subset.sha256)
tar xJf "$o/subset.tar.xz" -C "$d"
r=$d/5f4ed20eb09d4e669b10cbb7233dca99
python -m rua_r06.quarantine "$r" "$d/R06S001-shadow2.jsonl" | cmp - "$o/quarantine.json"
python -m rua_r06.check_tail "$r" | cmp - "$o/controls.txt"
python -m rua_r06.behavior "$r" | cmp - "$o/behavior.json"
```
