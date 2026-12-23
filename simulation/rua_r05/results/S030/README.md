# R05-S030 [H]｜连续交接成功，第二次放置保护终止

[Scientist] 本地设计、执行和初核，Monitor 待独核，未代签。2026-12-23 北京时间 18:51:48–19:06:57，固定 2305a20e，R05W，run 86c048b6b06d42f0aa359180918a5683。一次 Qwen4 Low 自主运行，沿用两原任务与原保护。交接由第一轮终答触发，不提供历史轨迹、真值或预定动作，无动作/请求/总 Token 上限。未新增模型权重、训练、服务器、硬件或付费调用。

## 原行为与任务窗

- 67次主请求，1122490输入、63742生成、1186232总 Token，无委托生成，307控制步含初始化。模型选择查点、手几何、预览和执行、自行观察及下放。无主动记忆查询或程序使用证据。第23轮给出黄盒终答，第24轮收到蓝块任务。原第58号用户消息是交接点，25–67轮43份压缩输入全部显示该索引。实测对原交接前后的执行索引逐项绑定，无缺标。S029对应历史未标。不能把后续行为差异归功于标记。
- 黄盒双侧自由夹持最大抬升88.19 mm，净Y −58.50 mm，自首次高位起−56.74 mm，桌面无指1.198 s，撤手120.02 mm。原目标完整效果成立，模型指出位移由TCP推算，独立物体位移另核。
- 蓝块双侧自由夹持最大抬升111.81 mm，净Y +66.72 mm，自首次高位起+63.31 mm。第45、48、51、55轮四次下放后离桌22.02、19.73、11.07、2.40 mm，各段无桌面接触。反馈 pose_without_support 有物理依据。其后主动重新抬起并在第62轮下放，末态有桌面接触与对夹。两目标窗均无可见邻物位移。
- 第63轮开爪采用 hand_or_table，与黄盒相同。前一控制边界 terminal_position 与 dispatch_table 均真。第6控制步子样本8起无桌面且只剩单侧接触，净空0.990 mm；8至15连续八个样本触发 release support lost。子样本16再次接触桌面，相隔16 ms。该步保留contact_latch及unknown，未重试、未撤手。末段桌面无指仅20 ms，不能据此确认稳定释放。两目标合计一项完整，整会话不计严格完整成功。
- 第64–66轮主动查回执、传感索引及原305步双图，最后输入逐像素核同。305步图像在开爪过程中，早于307步物理末端100 ms，不能断言最终仍被夹住。第67轮明确未确认放置或撤手，未盲重放。软件正常退出和保护终止同时成立。

## 限定归因

r01_a11_guard.Track.update 要求 hand_or_table 下无桌面时仍有双侧且符合相对位置约束的夹持。本例初触发时缺少双侧。A1Scope.contacts 在首个无效样本后禁用原确认字段，故末测的 supported=false 不能否定评价侧实际恢复接触。与 S029 最后一次同选项开爪对照，后者净空0.346 mm，6 ms 后重新触桌。六条释放中该选项也有四次正常结束。两次瞬态不足以判保护误拒或允许删保护，不能标成目标识别错误或认知负监督。未确认真机安全性。先核已有 supported_open 和零增量控制的适用范围，不为本例强制切换或加阈值。待人类现实经验校验仅限这种短暂脱离是否符合任务可接受的放置体验，不能替代物理保护独核。

## 证据与复核

原始工作目录 simulation/runs/ 下以 run ID 标识，完整本机包在 simulation/rua_r05/results/S030/evidence.tar.xz（41698892 字节，evidence.sha256），249份 run 原件清单 originals.sha256，已核 tar 与源及 SHA，未宣称异机完整备份。Git 最小包 subset.tar.xz 含所有 wire/response、ledger、控制审计、评价时序、XML、305步源帧与启动记录。监工可用以下命令在 simulation 原 benchmark 环境对账，不派发或生成。

```sh
set -eu
o=rua_r05/results/S030
(cd "$o" && sha256sum -c subset.sha256)
tmp=$(mktemp -d)
tar -xJf "$o/subset.tar.xz" -C "$tmp"
p="$tmp/86c048b6b06d42f0aa359180918a5683"
export PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
for i in handoff lower release; do python3 "$o/$i.py" "$p" | cmp - "$o/$i.json"; done
python3 -m rua_r05.ordered_placements "$p" | cmp - "$o/placements.json"
```

首次离线分析误把 source46 当作接触物体，断言拦截。该字段描述 post54/other，已改为从各次释放首样本中唯一合法指触对象取ID。原受理日志和评分未动。prior 与 prior-release 分别用同一核验程序对 S029 复算。boundaries.json 只核更短的目录分页，空列表不能用来否定正常压缩提示，详见 handoff.json。
