# 当前共同隔离入口（R05，2026-12-23）

从simulation目录使用对应平台已经验证的Python与环境：

```bash
python -m rua_r05 --help
python -m rua_r05 panda -- --help
python -m rua_r05 openarm-views -- --help
python -m rua_r05 openarm-simple -- --help
```

`panda`继承原任务文件/布局/工具选择。`openarm-views`接监工ResearchViews已有可选观测/身体/反馈栈；`openarm-simple`接H10保留腕视角预览的**单物体**入口，显式`--task hold`或`--task relocate`。它们只新增选择，不替换原八入口，不预设Agent调用哪些工具或如何运动。各自模型、相机、动作数值、保护和运行环境保持独立，统一启动命令不等于统一底层能力或跨本体迁移。

OpenArm命令级`OPENARM_SIM_ROOT`应指向当地已校验的资产根（含assets/v1和stock.urdf）；使用既有平台环境/部署清单，不因--help在Panda Python中通过就假定其物理接触引擎已通过OpenArm验收。`--vlm-port`、`--semantic-port`、`--deployment-file`、`--request-journal`均显式提供，入口不自动创建模型服务、下载权重或访问学校服务器。真实实验使用新ID/新日志，不能从这里操作真机。

当前实际结果与未决以RUA-experiments的management/stages/R05.md为准。帮助/导入/解析通过不是自主操作、认知收益或正式基线验收。

## 历史增量记录（以下保留当时版本与证据边界）

# R05 first integration increment [Scientist][HC]

R05-I00/S01/S03 candidate. Contributor Scientist. Independent review pending Monitor.
Management input 03da7fcb, execution parent b2a069ba. Existing R04 entry remains frozen.

Run from simulation with the established Panda environment and local Qwen4 service:
```sh
PYTHONPATH=.:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor ../../../v10/benchmark/bin/python -m rua_r05.run --id R05S001 --scene R04E --task-file /absolute/path/task.txt
```
This reuses Tasks, Continuous and trial directly. Task text is passed unchanged.
Direct actions, Python Workspace, professional planning and observations retain
their existing implementation. No new controller, protection, evaluator or
action sequence is introduced. No global task token/step/time limit is added.
The existing hardware context window remains verified at service startup.

Validation on 2026-12-22: two zero-integration entry tests passed in the existing
v10/benchmark environment. The first invocation from the repository parent used
the wrong PYTHONPATH and failed import, before any model or simulation creation.
The corrected invocation passed. Local port 11439 did not respond to the initial
read-only query; no model request or physics integration has been executed.

This is entry availability evidence only. Actual behavior, genuine in-flight
feedback-driven cognition, Memory and OpenArm integration remain to be completed.
Existing R04 Tasks/Continuous is a starting point, not a claim of full Duplex.
No learning eligibility or physical success is inferred from these tests.

Persistent instructions updated at /home/yjd/openarm_agent/AGENTS.md. Nested
historical Monitor role notes are historical; this device remains Scientist.
Shared technical library reviewed at management 03da7fcb. This increment reuses
our tested execution chain, without copying any new external source.

Second increment, S03: optional save_asset/read_asset support named JSON task
assets without Python execution. Values carry run/call/source/snapshot and remain
agent-supplied, unverified historical data. The append journal preserves revisions
and survives reopening. It is independent of active physical permissions. Reads
and saves remain possible with unknown physical execution, without clearing it,
querying a new body state or dispatching motion. This is task-local Workspace,
not cross-task Memory, validated knowledge or a replay mechanism.

Six zero-integration tests passed, including reopen, revision preservation,
nonfinite input rejection, corrupt sequence detection, duplicate-call rejection
and reads under unknown physical execution. No learned applicability or task
benefit has been demonstrated. R05S001 uses the previous d6d5ebdc entry and has
not received these new tools. Subsequent trials will record the new version.

S05 evidence increment: inventory() hashes the current raw files and enumerates
actual requests, responses, known token usage and responses whose usage is
unknown. It explicitly leaves task outcome and learning eligibility unevaluated.
The negative test verifies a delivery_unknown response remains unknown rather
than being counted as zero usage or cognition failure. Seven local checks pass.
Inventory is an offline record, not a complete-run certificate or scorer.

S04 candidate: --memory-file enables optional remember_experience/query_memory.
Without this option no cross-task tools or data are injected. Model-supplied
content is raw, unverified experience. Exact condition comparisons preserve equal,
different and unknown without declaring applicability, promoting knowledge,
executing actions or making negative supervision. Query uses a simple casefolded
substring and returns all matches, with no fixed top-k. This is the raw-experience
baseline, not yet reviewed conditional knowledge or demonstrated Memory benefit.
The eight offline tests include cross-task reopen and condition mismatch/unknown.
Next behavioral comparisons must keep task context and physical capabilities equal.

S02 groundwork: optional --sensor-stream uses the existing post-control sensor
observations and Clock publication. No renderer colour intervention is installed.
It publishes r05-frame-N.npz every five control steps (0.25 simulation seconds at
the inherited 20Hz controller). This is an explicit acquisition profile, not a
task/action limit. First velocity needs two measured states. Existing worker flags,
protection and goal controllers retain their paths. The new worker receipt binds
sensor_period_steps=5 separately from old fixed-capture cue profiles. Sixteen
offline checks pass, including inherited control permission/budget tests.
Physical tracking equivalence, publication latency and actual cognitive use are
not yet tested. This flag alone is continuous acquisition, not full Duplex.
R05S001 is still running the original already-loaded worker without this flag.

SensorSession adds optional sensor_history catalogue and selected actual image
access for this profile. It uses read_live identity/hash/time checks and existing
message encoding. Returned images are explicitly historical and never create an
action snapshot; reads preserve physical unknown. Seventeen offline checks pass.
No in-flight cognition or physical benefit is claimed by providing this tool.
Sensor read batching and real publication/tracking equivalence remain to verify.

S02 opt-in --duplex candidate implies sensor publication and exposes
schedule_review/read_review. The Agent chooses whether and what to ask; the
question attaches to its next motion. A read-only worker gets the first actual
post-start published sensor packet and calls the existing local inference helper
in its own archive directory. It has no actuator/session/evaluator access.
The main model must query and assess advice before selecting a successor.
No post-start packet means no model request. No review changes a motion or clears
unknown execution. Actual physical return and review completion are recorded
separately. Close shuts down physics through the inherited route and then waits
for outstanding cognition to preserve its evidence. One local review worker
matches the single-slot backend; this is no task budget.
Nineteen offline tests pass. This is unverified dynamic candidate infrastructure,
not evidence of effective Duplex or in-flight correction. It currently supports
advice for successor decisions; inherited revocation mechanisms are separate.
Idle-time physics still follows the original runtime and is not made continuous
by this flag. Real acquisition/control equivalence, effective model input,
in-flight vs late completion and main-model use must be checked physically.

Physical sampling check R05D003/D004 completed, code a93a4639. Each fresh
R04F world used 10 initialization + 10 current-state hold control steps, no model.
evaluation/trace.jsonl is byte-identical. All a11 fields except execution key and
all pairs fields except the first identity element match exactly. Independent
execution IDs are retained in originals. The first analysis incorrectly demanded
all-byte equality and failed; identity-only differences were then isolated.
Sensor steps15/20 contain actual dual RGB-D; existing message encoder and
SensorSession selected step15 readback pass with two images, no action snapshot,
and unknown physical execution unchanged. Full source/hash/result index:
results/sensor_pair.json. No claim about longer motion, load or cognitive benefit.
D001/D002 remain unexecuted. S001 continues separately, no retry.

Integration correction from Monitor review: the first R05 Session inherited Tasks,
omitting R04 PoseFeedback and PreviewSet extensions. It could reject independent
same-snapshot previews and lacked the more explicit rotation-parameter feedback.
Session now inherits PreviewSet, which already inherits PoseFeedback/Tasks.
The integration test checks the actual R05 parse path accepts two independent
previews, while inherited negative tests retain write/refresh/duplicate guards.
S001 remains the original d6d5ebdc runtime, including this omission. Its outcome
cannot be assigned exclusively to model capability. No running instance is patched.

S06 multi-goal entry now exposes existing trial(followup_tasks=...) through
repeatable --followup-task-file. Each additional user goal is supplied only after
a terminal response in the same session. Task state and historical results remain.
No success evaluator gates the next goal and no action sequence is injected.
Follow-up goal hashes are recorded separately. This is developer-specified task
continuation availability; autonomous multi-object behavior remains untested.

Broadened local regressions passed 60 tests, fixed source b83033a6. The first
broader invocation omitted repository-parent PYTHONPATH and one import failed;
adding the actual deploy package root gave 60/60. Logs retained at
/tmp/r05sync/regression.log and regression2.log. This is no physical regression
claim. Actual sampling evidence remains D003/D004 only.

S001 completed autonomously on d6d5ebdc, 69 model requests, 1,422,274 known total
tokens. Final answer claims success. Independent privileged offline assess(19)
reports dz=0.0935932721m, clearance=0.0932995900m, above30mm=true, reason=eligible.
Episode end locked=false/unknown=false. This is an observed lift/hold result,
not a claim of efficient behavior or long-term retention. No post-answer physical
integration was appended. Final language estimates 13–14cm table height from a
visible surface, above the privileged object's ~9.36cm rise; retain the discrepancy
and do not promote the whole answer as exact numeric supervision.
The original entry omitted existing multi-preview/PoseFeedback support; later
b83033a6 repairs this. Its 69-turn cost cannot be attributed exclusively to model.
Raw run and all file SHA/usage/final/physical indices are results/S001-inventory.json.
Independent Monitor review remains pending; original trial is never rerun as S001.

R05D005 completed on 7d4ae685. Real step15 dual images were acquired and submitted
to local Qwen4 during the developer-controlled 54-step empty-hand hold. The
review finished 5.139271638 wall seconds after the confirmed motion return.
Capture/send were in-flight; cognitive completion was late. One review used
705 prompt + 613 completion = 1318 total tokens. No successor was executed.
The model described visible coloured objects and an apparently empty hand.
This is controlled timing evidence, not autonomous selection, useful intervention
or sufficient physical understanding. S002 shared the backend; queue/encoding
and inference timing must not be generalized to an unloaded backend.
Exact request/source/result times, usage and raw-file hashes: results/D005-timing.json.

S002 ended autonomously on d4d43a28: 28 requests, 454128 tokens, 116 total control
steps. Independent assess target19: rise48.2316mm, clearance48.8661mm, eligible.
Measured Y displacement after first >30mm airborne event -40.6863mm, neighbor
max displacement ~4.51e-17m; terminal unknown=false/locked=false. Final claim
of holding/transfer is consistent with these local physical measurements.
No asset/memory calls occurred, so this provides no Memory/Workspace benefit
evidence. Full actual wire hashes and separate physical metrics in
results/S002-inventory.json. No post-answer integration added; Monitor review pending.

Scientist independent review of Monitor 88341912 / M05-AUDIT01:
61 archived files matched declared SHA/length; 10 manifest entries unavailable
in the compact package remain unverified. Recomputed the original evaluator from
actual archived physics/contacts/config/layout/stages, exactly matching its
evaluation.json. Registered yellow block placed=true, max lift81.3996mm,
zone error0.97864mm, stable support/withdrawal true. The legacy root placed=false
belongs to a different original target binding; use registered object and keep
both fields, never rewrite legacy scores.
11 actual client requests/responses total139131 tokens. Decoded every image in
each real request. Both3.675s window images first mentioned in turn6 but their
pixels were never delivered. No claim that model saw and failed to recognize
the window event. Full service-wire/token-log matching is not independently
proved by this compact package. Eight Monitor progress/real CPU bridge protocol
tests passed from its fixed exported source, no server/model/physics calls.
Independent review result: results/monitor-M05A01-review.json.

Common candidate9571d23e source exported to /tmp/r05sync/common and selected ahead
of the scientist working copy through PYTHONPATH. Actual module __file__ verified
for both rua_r05.workspace and rua_r05m.progress. Thirty-five relevant combined
tests pass, including task assets, memory, sensors, review lifecycle, shared
preview/feedback guards and Monitor progress/CPU bridge controls. This checks
candidate source compatibility only; no common full-agent physical run or
production deployment is inferred. Output results/common-9571d23e.log.

Correction to the immediately preceding export-check entry: first verification
of __file__ failed because Python put the current directory ahead of PYTHONPATH.
Thus the original 35-test run mixed scientist and exported monitor source and
did not prove the claimed fully exported-source check. A second real export
attempt exposed missing calibration and robot_actions dependencies, then child
bridge tests lacked exported PYTHONPATH. Fixed by exporting the exact same
commit's docs/config/src/integrations/deploy and explicitly inserting export
first in the parent interpreter and child PYTHONPATH. Final35/35 passed and both
actual __file__ paths point to /tmp/r05sync/common. All originals remain in
/tmp/r05sync/common-corrected.log, common-final.log, common-final2.log.
Authoritative final output results/common-9571d23e-corrected.log. This corrects
the prior claim without changing its archived output. No model/physics rerun.

S003 completed with an engineering confound. After first answer turn22, the new
yellow-box user task was in actual request23, then missing from actual requests
24/25 after historical compression. The Agent answered the old blue-cube task.
Do not label this as refusal or inability to follow the missing task. Raw requests
and outcomes preserved in results/S003-inventory.json. No assets/reviews were
called. Context projection had preserved initial goal/latest tool round, dropping
the later user goal. Candidate fix retains the actual active user task in indexed()
BEFORE inherited real-template counting. research_followup updates its identity;
initial task is bound explicitly. No answer, action, coordinate or hidden truth
is added. Old full history is not edited, task text is repeated only if absent.
Fourteen relevant checks passed, including actual S00323/24/25 wire regression;
that local-archive regression skips explicitly when the originals are unavailable.
S003 is not rerun or repaired in place. New behavioral verification needs a new ID.

Independent-review handoff: results/review-compact.tar.xz (14,288,416 bytes),
hash737a5ed868ce53aeb22a071202780177f7d76f081661715de18af2ab85b60e47.
Reuses r02_pack PNG dedup; original evaluation JSONL compressed jointly.
python -m rua_r05.check_review_pack rua_r05/results/review-compact.tar.xz
reconstructs included wire bytes in memory, checks278 original file hashes and
lists omitted original files explicitly. No file extraction, simulation or model.
The omitted raw NPZ/source XML remain mapped local runs; this is not a full
remote backup. Expected manifest results/review-compact.json and check output.
Includes S001/S002/S003 original request/response, episode/control/evaluation
evidence for Monitor independent review. Does not include active S004.
The first locally generated21MB gzip-nested draft is not uploaded. Its original
local draft is kept under ignored results/review-originals.*; no historical
experiment files were removed or rewritten. This single compact evidence object
is uploaded to make the existing claims independently reviewable.

Monitor requested D005 originals: results/D005-originals.tar.xz includes exact
nested model wire/response, timestamps, episode/control/evaluation records and
the actual step15 source NPZ used by that model request. Every included byte
verified against manifest results/D005-originals.json. Other original NPZ are
explicitly omitted, full original source remains local. No rerun or simulation.

I01 incremental independent review, Monitor f1d47d63: diagnose_stale now adds its
dedup key only after a successful /diagnose request. Failed diagnostics therefore
remain retryable while generation is neither restarted nor automatically cancelled.
Ten exported-source guard/progress/real CPU bridge tests passed independently.
This does not establish deployment on robot-04 or zero callback overhead.
Monitor3c23dbaf contact/alignment waypoint remains an opt-in candidate pending
its physical evidence; not switched into the local Panda/default route.

S004 completed on60d44d44:42requests815669tokens166control steps, second task
present in every actual post-followup request. First task measured lift77.116mm,
post-high +Y55.663mm, final table/no-finger tail1.116s with0.641mm drift,
withdrawal104.444mm. Second task target remains supported, no lift. Last approach
stopped contact_latch after22steps at total166, end locked=true/unknown=false.
At substep[22,19] actual finger16 contacted body20 at -0.0383mm signed distance.
Expanded XML identifies body20 as basket_1_main. This is adjacent basket contact,
not proof of a false protection. No guard is relaxed and no retry is appended.

A whole-trajectory assess(target21) flags prior correct first-task blue lift as
non_target_lift. That diagnostic is preserved but is inappropriate as second-task
supervision; second-task-only window returns supported/no lift. Record goal
boundaries before assigning supervision. The final model truthfully reports
interruption and uncertainty, though it lacks this privileged contact identity.
No outcome or universal failure attribution is promoted to learned knowledge.
Exact actual inputs, task preservation, both answers/physical results and
contact evidence: results/S004-inventory.json. Independent review pending.

S004 precontact evidence: model's p5 target(-.004,.124,.12), yaw0 preview
reported palm0/finger6 visible overlaps and aperture visible_samples0. It later
directly requested that goal. This provides a concrete warning-to-decision
relation to examine, without making nonzero overlap a universal failure rule.
Actual OSC path differs from ideal preview; target contact vs neighboring
contact is not determined by counts alone, and no alternative's feasibility
has been established by this trial.

Post-run evaluation-scope candidate: task_evidence.window selects only a measured
task interval and requires its exact recorded boundaries; no step-to-time rate
conversion or full-trajectory fallback. It never imports into the online policy.
S004 regression binds research_followup.state_id to actual preceding receipt.body,
then confirms old whole-episode non_target_lift vs second-window supported.
Six context/scope tests passed, including missing/invalid boundary negative
controls and the real archived counterexample. Old evaluation and raw rows are
unchanged. This is an offline candidate pending Monitor review, not a replacement
of official task scoring or automatic training eligibility.

I00 common launch gateway (incremental, not complete body-contract unification):
python -m rua_r05 panda -- <existing Panda run arguments>
python -m rua_r05 openarm <existing Monitor openarm_trial tag condition port>
uses the original body entries, preserving arguments, all exposed body tools and
their independent protections. No service/worker/reset/model side effects occur
while parsing/help; actual execution is the selected backend's responsibility.
OpenArm still uses its registered experiment profiles and separate runtime.
A shared launcher does not prove common tool semantics, arbitrary-task OpenArm
evaluation, cross-body policy transfer or both backends physically validated
through this gateway. No new backend is silently selected. Eight offline
launcher/context/task-evidence checks pass, with actual runpy mocked for routing.
Further integration must use Monitor's actual environment and evidence contract.

OpenArm gateway dependency is supplied by Monitor on research/r05-integration;
the scientist branch alone intentionally does not duplicate rua_r05m. Use the
common candidate for that route. Missing Monitor code remains an explicit import
failure, never a fallback to another body. Gateway routing tests do not start it.

S004 independent review handoff: results/S004-originals.tar.xz (5,890,988 bytes),
SHA4a57f73b6788f5f263037f2532a01126f862e3eb36aa3523201e2887523e525d.
Source run337b2a0503a149d8bbcad4a4103a078a, execution60d44d44. Exact actual
expanded XML, request/response, episode/control, and compressed a11/pairs/boundary
included using existing r02_pack. Included files were restored in memory and
SHA-checked; omitted originals explicitly listed in S004-originals-check.json.
No raw run deletion or full remote backup claim. This supports Monitor review
of follow-up input retention, task boundaries and real finger/basket contact.

Monitor I01-P06 repeated-task counterexample accepted: matching any historical
same-text user message cannot prove a new identical user request survived
compression. Candidate now binds initial user task to current_user_task event and
follow-ups to the actual research_followup emitted identity. Context appends the
actual task text with its event ID before template counting; old task/answers do
not suppress a new event. Existing archive remains untouched. Repeated same-text
synthetic regression preserves both event identities and deduplicates only the
same event. Seventeen related tests pass; actual repeated-task behavior pending.
S005 retains its original source, not hot-patched. Not an added task/action limit.

S03/S04/S02 uptake audit is now reproducible through optional_audit.py. It reads
actual tool declarations and actual model calls per request, lists missing replies
as unavailable and distinguishes an unoffered selection. It does not infer
execution from selection or benefit from availability. Two synthetic negative
tests pass; exact S004 optional-tool availability/selection table is stored in
results/S004-optional-audit.json. No new model/physics run. This prevents absent
voluntary use from being hidden by successful direct-action tasks.

S02/S03 historical-image projection correction: sensor_history's descriptive
label did not start with the inherited shrink() sentinel "Historical only.".
Although it explicitly denied action permission, the old projection might choose
that archived pair as the latest dual image. Changed only the label to the existing
historical sentinel; no new time threshold, image loss, action rule or protection.
A regression with both a current pair and a later historical pair confirms current
pair retained, historical pair not substituted. Nine relevant tests pass.
S005 has made no sensor_history call as of the check, and remains original source.
This is a candidate engineering risk, not a demonstrated earlier model failure.

S005 real batch-read counterexample: turn77 combines recall/hand_relation/experience,
turn88 hand_geometry/experience. Both rejected as unsafe concurrent actions because
experience was not in inherited read set, despite being read-only execution history.
Candidate Session extends existing protocol only for experience/read_asset/
query_memory/read_review with other existing pure reads. Image-producing tools,
refresh, programs, memory/asset writes and motion combinations stay rejected.
Fifteen relevant tests pass, including both actual raw S005 replies and negative
mixed-write/refresh examples. No actor, protection, snapshot binding or motion
permission change. S005 original source retains all five per-call rejection
records and continues unchanged; costs cannot be attributed purely to cognition.
Online receipt/behavior verification remains pending.

After repeated-task event retention, historical-image projection and actual
read-batch corrections,47 targeted tests passed at6dcc87e7, including measured
task windows, optional tool uptake, persistent assets, Memory, sensors, review,
preview/rotation/refresh guards and inherited physical-budget negative controls.
Output results/latest-6dcc87e7-regression.log. No physics/model replay.

### S005 completed first goal [Scientist][HC] — actual empty closures and recovery

Scientist ran e1418d1e. No Monitor independent signature yet. First window ends
at the measured research_followup state after answer60 (193 steps, 9.65 sim s,
1,223,350 root tokens). R04F maps yellow to body19 and blue to body21, unlike
R04E. Offline reproduction from simulation: python -m rua_r05.recovery_audit
runs/919fc9dc83cd4bb6a9a585d07eebf543. See results/S005-first-window.json.
Closure turns6/13 at measured TCP heights119.76/118.84mm leave gaps4mm with
no finger contacts at either endpoint. Both actual empty receipts are present
in the immediately following model inputs. The model reopened, later approached
lower and closed at30.17mm on turn45, measured gap50.64mm, opposed contacts on
body19. Same receipt delivered. Actual unsupported opposed lift71.4mm over
settled height, negative Y59.54mm since high, net negative Y55.31mm, ending
table contact without fingers1.018s with0.294mm drift and TCP retreat89.47mm.
The blue neighbor stayed put. Empty attempts and eventual task recovery are
observed. No causal credit to one signal, no exact-center claim from surface
samples, no automatic training label, no conclusion yet about the second goal.

Intervening seven nonunit_quaternion refusals remain. In request21 the body
reported last component 1.3224519522543957e-05; the actual model response used
1.3224519522544. This magnitude change is present before execution. Rejecting
that invalid quaternion is not evidence that the lower pose is unreachable.
Do not silently modify the intended pose or relax the original guard.

### R05-S02 [Scientist][H] Per-command sensor pacing diagnosis

Scientist implemented and ran, Monitor independent review pending. S005 original
sensor clock uses one origin for the episode. Its inputs 194–213 span 0.95 sim s
and 0.6071 wall s, with the first input 2203.84 s past the old deadline after
serial model pauses. This clock can permit catch-up. It cannot support a claim
of continuous real-time cognition. No changes to that trial. The isolated sensor
worker now re-anchors pacing at the first input of each accepted command and
records the execution boundary. No new idle actions or changes to commands,
guards, sampling, controllers or older cue profiles. Paused idle physics and
within-command compute overruns remain. This does not implement full Duplex.

D006 (2966204f) and D007 (199874f7), separate fresh R04F, zero requests,
10 reset + 20 empty hold control steps each. One-second pause between holds.
Second command initial scheduling lag 1.099913 s vs 0.000037 s. Both actually
ran slower than nominal for these two short holds under load. The old-arm
probe did not reproduce acceleration here. State/control traces byte-identical,
753 a11 rows and pair records equal removing only execution session prefix.
This checks timing accounting and physical parity for these examples, not
latency improvement or held-object behavior. Original trial logs retained.
Initial ad hoc audit treated pairs as dicts and globbed a historical fixture.
Corrected explicit run paths and list parsing in pace_audit.py. Test command
python -m unittest rua_r05.test_clock rua_r05.test_duplex r03re_test (13 pass).
Reproduce with python -m rua_r05.pace_audit runs/033126f2bd8743188479ed0dfe00c283
runs/f0bb95cc7990445cbc38e8af592b7c5c. Full clocks in results/D006-D007.json.

### I00/I01/S05 [Scientist][HC] Cross-body evidence and Monitor integration

Common candidate ca693b45 integrates Monitor 0f5aa9f5 with 86fed579. Scientist
maintains the gateway and audited client histories. Monitor authored the OpenArm
simulation entries, ran M05-A01 and owns server validation. Scientist executed
Panda S001–004. Reciprocal review of the new adapter remains pending. No
hardware, training, server action or formal adoption in this check.

From simulation with the existing Monitor environment and monitored service
only, the equivalent launcher forms for Monitor are
`python -m rua_r05 openarm TAG change PORT`,
`python -m rua_r05 openarm-layout TAG PORT R05N02` and
`python -m rua_r05 openarm-multi TAG PORT`. Use fresh IDs, the registered
service and original trial protocol. Existing Panda CLI unchanged. Session
setup comparison retains original prompts, configurations, API, controller
classes, unlimited task budget and monitored client. Test intercepts study.run
before simulation or service. It cannot prove a server run via this CLI.
Initial test compared class object identity across runpy and imports; corrected
to base type, class name, sim class and exact native setup equality.

Run `python -m rua_r05.exchanges Panda RAW_RUN` or replace Panda with OpenArm.
Offline only. Original single-session physical execution IDs, decision,
observation and experience links are retained where present, with native
operation IDs on OpenArm. This does not synthesize missing OpenArm permissions
or equate a completed attempt with physical success. Original client requests
and responses, not hidden object labels, provide the next-wire test. Counts
exclude background and internal program calls. A historical receipt referenced
again is not another execution. Integrity tests include ambiguous IDs, modified
commands/effects, missing authorization and wrong run/attempt/observation.

Five archived sessions in results/common-exchanges.json. All 246 Panda and
10 OpenArm model tool-call IDs had same function history and a matching tool
message in the following request. 10+7+9+10 Panda execution chains bound,
including an interrupted contact_latch. Two OpenArm operations linked. OpenArm
requests use native zero-based indices. M05-A01 index6 place_on_support had
dispatched=false, stale_snapshot. Index7 requested a new snapshot, then index8
resubmitted the same placement XY and operation number with the new snapshot
and a completed operation. See separate physical evaluation of the placement.
This is a real correction of a stale reference, not proof of transfer or of
what caused the change.

Initial Panda audit saw 9/10 S004 bindings because the interrupted receipt is
nested in a physical_stop envelope. Handling that envelope recovered #38→39,
without treating later last_receipt history as fresh execution or inferring
physical stop (explicitly not established). Delivery alone cannot establish
use. S003 lost its new goal despite correct tool feedback delivery. S004
was locked despite preserved feedback. Neither is generic negative supervision.
Standalone Monitor evidence_check invoked with M05-A01 alone checked the
sparse subset then lacked its second historical subscription argument. This
is not counted as a full pass. No remote service journal verified here.

21 tests via python -m unittest rua_r05.test_common rua_r05.test_exchanges
rua_r05.test_launcher rua_r05.test_entry rua_r05m.guard_test
rua_r05m.progress_test rua_r05m.bridge_test. CPU synthetic local bridge only.

### [Scientist][HC] S03 / S05 read-only reconciliation, S001–004

Run `python -m rua_r05.checkpoint <run> ...` on the full private originals
with the same local MuJoCo 3.2.7 and XML assets. See results/S001-004-checkpoint.json
for input digests and the resulting historical state. No policy input, online
state restoration, controller replay, fresh observation, or renewed authority.
Missing or unknown boundaries remain unresolved. An interrupted operation can
have a valid measured effect without stop confirmation. S004 stays isolated.
An initial draft rejected *any* worker error, losing S001 partial endpoint
feedback and the S004 contact halt. The reader now checks the recorded reason
against the linked effect and retains both error sources. S001 partial is not
credited as full motion. 13 checks via
`python -m unittest rua_r05.test_checkpoint rua_r05.test_exchanges rua_r05.test_assets`.

All 36 operations plus four initializations have distinct position samples.
Trace qpos → r01_shadow.Static.reset → grip site equals terminal A11 XYZ exactly
in all 40. Worker end46.eef equals only the pre-integration sample at substep
24 of 25 in each last control cycle, 4 ms before the terminal timestamp;
max distance 0.546 mm. A one-substep reverse Euler position diagnostic did
not match (max 0.274 mm remaining). This is a source timing distinction, not
evidence of task failure, sustained drift, or authorized safe restart.
panda11.state combines cached robot0_eef_pos and simulation time, r01_d046.decorate
records it, r01_scope.integrate samples before each step while finish forwards a
terminal position copy. robosuite single_arm.eef_pos reads site_xpos on its
observable cadence. We cannot infer the age of other signals or all future
readings from this match. Do not offset online measurements, change guards or
label decisions on this basis. Actual reconnect and fresh body reconciliation
remain untested. Execution and analysis Scientist, independent review pending.

### [Scientist][HC] S003/S005 task context and measured-point retention

Run `python -m rua_r05.retention RUN 61 148` and
`python -m rua_r05.sheet_probe RUN` on the original S005 archive. The latter
uses Qwen4 template counting only, reconstructing the capture suffix from the
original native calls, dual-view index and successive directory entries.
Results S005-61-148-retention.json and S005-148-sheet.json. Across 88
post-transition requests, 56 did not directly retain all prior same-capture
surface receipts by call ID. 136 successful reads, only seven repeated pixels
across rounds. 138–148 added 27 with no exact repeats. Absence from the wire
is not erasure from recall, and novel pixels need not be useful. Do not infer
agent indecision, actual information gain, or the cause of a physical failure.
At 148 one of 25 past measurements was directly present. Optional sheet adds
the other 24, 11174 → 14451 prompt tokens, available output 21586 → 18309.
No generation, no movement or change to S005. Capability benefit unknown.
Reused native history/recall and real template counting. No extra camera,
privileged input, compulsory recall or change to planning. 53 tests passed
using integration imports and raw Scientist archive cwd. Sparse tree alone
skipped four, first cwd-only attempt imported stale modules (7 loader errors);
resolve import roots before changing data cwd. Independent review pending.

### [Scientist][H] Actual S005 independent preview/read batches

S005 turns100/120 combined preview_move with surface_point/hand_relation.
Inherited PreviewSet accepted only preview plus hand_geometry/read_body_state.
Both original batches returned unsafe concurrent actions without dispatching
movement. Turns77/88/110/129 exposed independent history-read mixing.
results/S005-read-batch.json preserves each native function, next-wire tool
receipt and SHA256, beside the candidate parsed calls. Reuse r03c.protocol
for preview plus existing pure reads, same real validators for each dispatch,
no movement/write/refresh in the batch. 54 tests including the six originals
passed; failed and unknown execution remain unaffected. No live replay.
No claim previews are always useful, collision-free or semantically correct.
Scientist implementation and parser verification; Monitor review pending.

S009/S010 source is advanced together before either trial starts to include
this proven parser correction. This shared repair is not credited to point
retention. Original S005 remains e1418d1e. No run has been restarted.

### [Scientist][HC] S04 query delivery and source conditions

Use python -m rua_r05.memory_delivery RUN LAST_COMPLETED_TURN. The last turn
requires its actual next wire. Audit real calls and returned records, explicit
condition match/difference/unknown and provenance. Adoption, trust and physical
benefit remain unknown. S005 through160 selected query_memory at110/129, both
actually rejected unsafe concurrent actions in e1418d1e, with zero returned
records. No claim that querying Memory failed to help after retrieving evidence.
Do not pool these as valid Memory treatment. Existing parser candidate can parse
them, but the original requests are not retried. No evaluator, source journal or
future data is injected. Research/r05-evidence is an offline branch keeping the
queued paired trials' source immutable. Scientist implementation and analysis,
Monitor review pending. Two test methods cover condition/delivery negatives and original Memory reuse.

### [Scientist][HC] S005 post hoc pixel attribution, turns163–165

pixel_diagnostic reads packet69/actual.xml/source.jsonl/final qpos and original
requested pixels, then calls mj_ray with all geometry and visual group1 only,
at offsets -.5/0/.5. Zero integration, no render/model generation or online
feedback. results/S005-163-165-rays.json. Actual unchanged physics step228.
The eye-in-hand point200,315 intersects blue visual body21 across offsets.
Agentview175,252 and188,260 hit floor; 200,250 and205,250 hit body24 cream
cheese. Point170,250 changes between blue body21 and floor with subpixel
offset. Point188,244 can hit gripper; compare explicit geometry profiles.
This is privileged diagnostic evidence of sampled surfaces, not a new input
or task-success criterion. Measured median depth and final-qpos ray can differ
through subpixel phase, sampling time and visual/collision geometry; no
automatic ground-truth label for the image as a whole. Preserve this competing
explanation before blaming repeated cognition. Scientist execution/analysis,
Monitor review pending. No standalone claim of general perception defect.

### [Scientist][HC] S005 selected depth disagreement is at an occlusion edge

MUJOCO_GL=egl python -m rua_r05.raster_diagnostic RUN 69 213 226 227 228.
Static forward plus offscreen depth, no integration or model generation.
For the selected188,244 pixel, stored1.039016m versus final-qpos render0.977169m;
the stored3x3 patch contains both ~.977m foreground and1.039m background.
Static step227 at the same pixel gives1.039018m. Final-state render mean absolute
difference across all pixels1.171mm, with1568/147456 over1mm. Prior full step227
has6629 over1mm. Thus matching one pixel does not identify a whole image's
sample state. Evidence supports edge sensitivity as a competing explanation,
not a camera calibration failure or63mm point-estimation error. Exact camera
sampling instant within the last control cycle remains unverified. Review the
native observable sampling and pairing before changing any online geometry.
The privileged diagnostic is not fed back, used as training labels, or allowed
to alter S005. Execution/analysis Scientist, independent review pending.

### [Scientist][HC] Actual voluntary Workspace program in S005

python -m rua_r05.program_delivery RUN 167. Native Qwen4 generated a21-pixel
grid program, executed through the inherited restricted interpreter, reading
surface_point and rounding the returned geometry. The exact native program,
21 linked intent/decision/metric/result records, next-wire output and source
hashes are in results/S005-167-workspace.json. Each returned row numerically
matches its own sensor measurement. The effective next system input advertises
Historical saved keys: ["cube_map"]. No physical execution was dispatched,
state remained228 steps. The Agent next requested read_asset("cube_map") at171
alongside other reads; original mixed-batch rejection is a separate interface
issue. Native Workspace saved[] and named Assets are currently separate stores,
so the shared word "saved" does not establish cross-store retrieval. Do not
claim retention or reuse has succeeded from a key declaration alone.

This is autonomous measurement-program organization evidence, not a successful
grasp program, verified object identity map or demonstrated cost improvement.
The model chose these pixels and structure; no developer grid or correct
object location was supplied. Developer restrictions still define interpreter
primitives and allowed tools. Original program/replies were not replayed.
Scientist audit/execution; Monitor review pending.

### [Scientist][H] Read existing Workspace data through named asset access

S005171 requests read_asset("cube_map"). Original parser first rejected its mixed
batch, so a missing-key result was not actually delivered then. Separate offline
reconstruction from the original167→168 result confirms the old Assets-only
reader would report unknown asset key even though Workspace retained that key.
results/S005-171-asset-access.json preserves this distinction. asset_access.read
returns the existing named store unchanged plus explicitly separate Workspace
value/source when present; the catalogue includes workspace_keys. Same-name
values are both preserved, not selected or merged. Deepcopy prevents reader
mutation. Session Workspace provenance is explicitly not indexed per value;
values remain unverified, ephemeral across process loss, without authority.
No fresh body state, synthesized observation, physical execution or automatic
learning. Frozen queued source29b8ab97 remains unchanged. Candidate is confined
to research/r05-evidence. Initial sparse checkout missed harness01, restoring
tracked Python sources fixed imports; full56 methods passed with raw archive
cwd and explicit candidate import roots. Runtime recovery/persistence and
physical advantage unverified. Scientist implementation and offline checks,
Monitor independent review pending.

### [Scientist][HC] Closed-run collection, no automatic scoring

python -m rua_r05.completed_run RUN NEW_OUTPUT.json. Reuses checkpoint,
exchanges and optional_audit. Records root prompt/completion/total usage,
delegated usage separately, actual model terminal messages and tool counts.
Output is exclusive-create. Original end/unknown/locked retained. An
unresolved sub-audit remains unresolved, rather than hiding the whole run.
No task success or learning eligibility is assigned by tool/event counts.
Actual S00442 responses815669tokens match previous frozen accounting; all
three native audits collected, including isolated final checkpoint. A live
S005 rejected before writing output. No model inference, physics or replay.
This supports later independent physical/outcome evaluation, not automatic
task closure or knowledge admission. Scientist implemented and verified,
Monitor independent review pending.

### [Scientist][HC] S005 end and first Memory trials actual outcomes

S005421 root responses5924615tokens, end locked=true/unknown=true. First
yellow transfer remains independently evidenced. Final419 call selected
frame=world xyz_m=[0,0,.06], an absolute point; its final language calls it a
+.06 vertical move, which does not match native intent. Last worker ran7steps
318→325 with payload collision at7,19; receipt unknown, no stop confirmation.
Policy saw unknown and stopped. Native execution-chain audit incomplete, exact
failure path still under investigation; no replay. Prior source/effect timing
and perception ambiguities remain. Full originals retained privately; digest
and original last feedback in results/S005-closed-summary.json.

S006 empty journal and S007 raw historical excerpt completed fresh R04E.
14/21requests,251523/376885root tokens. Independent A11 motion audit found
102.335/77.186mm unsupported opposed lift, final recorded object retained
between fingers. Neighbor displacement below floating-point significance.
S007 selected no optional Memory query, so this is not successful Memory
retrieval treatment. See results/S006-007-physical.json; single trials do not
establish comparative benefit or generalization. S008 still live at16:14.
Scientist execution/post-run audits; Monitor independent review pending.

### [Scientist][HC] S005 unknown boundary localized

Original READY186 exists, packet186 has325steps/contact_latch. Offline original
r01_ack.confirm with packet186 and the worker's hashed proof reproduces
ValueError at line37: row.errors contains payload collision at7,19, and
receipt.status=unknown. Thus the ack rejection is not a missing READY or
timeout. This distinguishes why unknown was reported from why physical
collision occurred. No change to safety or treating unknown as confirmed.
The exact reason payload contact is registered as audit error needs separate
physical/code review. Original unknown and incomplete chain retained.
results/S005-unknown-diagnosis.json. Scientist analysis, Monitor review pending.

### [Scientist][HC] S005 second goal: physical lift despite negative model report

Correction by additional privileged physical evidence, preserving the original
terminal answer and unknown state. payload_window.py binds the actual follow-up
boundary9.65s and R04F body21. Blue cube free/opposed rise44.303mm; samples over
30mm span16.084–16.250s. The final recorded terminal also has two-sided contact
and43.726mm table clearance. At16.236s substep7,19, body21 touched prior yellow
body19 with two recorded geometric contacts. This explains the payload collision
trigger. The absolute [0,0,.06] command translated horizontally while lifting;
it was not a vertical increment. Actual gap~50.76mm corresponded to a held cube,
despite final language calling it open. These do not establish post-stop holding
or full task success: unknown ack/isolation and missing confirmed stop remain.
Do not label this as no physical pickup. The model lacked confirmed post-action
evidence; discrepancy is not solely proof of a model perception error.
Results S005-second-goal-physical.json, zero integrations/inference, original
raw unchanged. Scientist post-hoc evaluation; Monitor independent review pending.

### [Scientist][HC] S006–008 complete, Memory effect unestablished

Empty/raw/conditional memory trials ended with14/21/33root requests,
251523/376885/616452tokens. S008 max free opposed rise87.854mm, final net
84.603mm, target still opposed and airborne. Both S007 and S008 selected no
Memory query. All three have physical grasp/lift evidence, which shows preserved
operation but cannot establish retrieval adoption or causal benefit. Do not
force a query or rewrite treatment descriptions to infer success. S008 output
claims holding; post-stop duration beyond recorded samples unverified.
results/S006-008-physical.json retains object, contacts and actual end.
The independent Monitor review is pending. Fixed seed/layout and one trial per
arm limit statistical claims. All six queued signal trials ended normally;
timely evidence/decision/physical outcomes are still being analyzed, not scored
from the normal process exits. S009 began with its frozen source as registered.

### [Scientist][HC] D008–013 actual timing and physical successor

signal_results.py reads the six fixed-prefix runs, clock, native response and
independent A11 object history. Pair cue live/serial chose+X, unrelated live/
serial chose-X, same live/serial chose-X. Within each pair reviewed wire hashes
match, though state trajectories and timings after prefix differ. Root tokens
3250/2979/3275/3846/2652/2540 in registered order.
Ready minus actual step81 physical sample: +6.425/+5.932/+9.792/+10.489/
-0.141/+1.145s. Only unchanged/live finished during prefix, at last physical
sample77. Other cognition completed during controller-held waiting; this is
not evidence of timely ongoing-action correction or a latency benefit.
All actually issued successor moves report motion_completed. Independent object
displacements from consumed handoff to final tail are recorded separately from
whole-run net movement (which includes the fixed pick). Grasp remains an ES10
developer prefix. Conclusions about direction require the task colour mapping;
first external model decision did request step20 in each case. No automatic
routing, policy update or expanded runtime permissions. Results preserve full
history, timestamps, call, hashes and physical measurements.
Scientist execution/analysis, Monitor independent review pending. Single each,
not a stable causal/generic real-time performance claim.

### [Scientist][H] Monitor I01-P01 journal multi-holder defect

Assets.put formerly allocated revisions from per-instance cache. Monitor
reported [1,2,2] from two holders. Candidate uses Linux flock on the existing
journal, refresh/decode under exclusive lock before assigning revision,
append/flush/fsync before release; readers use shared lock and refresh.
Memory.query also refreshes. Reuse standard filesystem locks, no database
or online approval. Existing malformed sequence and truncated tail still
raise, and invalid user JSON is checked before file creation. Offline tests
include two stale holders, explicit corrupt-tail preservation, and two processes
with20 writes, revisions1–20. 59 full candidate test methods passed against
Scientist historical archive cwd. Scope local Linux cooperating writers, not
a cross-host distributed store. Do not delete/replace a live journal inode.
Crash/power-loss guarantees beyond fsync and explicit corrupt-tail detection
are unverified. Original Monitor counterexample and logs unchanged. Candidate
research/r05-evidence only, frozen running versions untouched. Scientist fix/
tests, independent Monitor recheck pending.

### [Scientist][HC] S009 first goal measured, second still live

Frozen29b8ab97 default/no-sheet R04F: first27root requests494615tokens,
137steps at followup6.85s. Actual body19 max free/opposed rise48.482mm,
Y displacement since first high-60.088mm, final netY-55.253mm; table/no-finger
tail1.224s, drift0.247mm, withdrawal117.832mm. Original native close receipt
delivered exactly next wire. Results/S009-first-goal.json generated by existing
recovery_audit, no extra inference/integration. This confirms first-stage
placement only. S009 second task is in progress. Do not compare its first stage
to earlier single-task groups as a causal interface or memory improvement.
Scientist executed/assessed; Monitor independent review pending.

### [Scientist][HC] S006–008 compact originals prepared

handoff.py reuses r02_pack wire/image dedup and adds byte-restorable compressed
A11/pairs/boundary independent physical records. Local
runs/r05-handoff-triad.tar.xz contains the three closed episodes; hashes and
coverage in results/S006-008-handoff.json. Archive reread/decompress and PNG
restore matched169 included originals against individual original hashes.
Full source NPZ/XML and declared omissions remain at original paths; this
is not a full backup and the9MiB binary is retained locally, not uploaded to Git.
Monitor can request the actual local archive via approved transfer or use
the original paths on the same device. No claim of off-device backup/review.
Scientist prepared/verified; Monitor independent receipt pending.

### [Scientist][H] Monitor segment_view bc13de6 source review

Fixed bc13de6ac9ed3ac1481bfea719acb04438a4edf3 semantic_view.py,
semantic_view_test.py and inherited sam3_geometry.py read directly by Scientist.
The tool appends to original setup, leaves existing sim_class/control intact,
validates current snapshot both sides of inference and binds query/image/masks/
weights/request identity before visible geometry. Returned recency correctly
states same stored capture, not a new exposure. Zero instances are not proof
of target absence; returned geometry remains candidate evidence.

Read-only review is not reproduction of Monitor's real SAM04/D01 test. Tests
refer to Monitor's native fixture path, unavailable here; no replacement fixture
or local/server model call was fabricated. Current SegmentService polls until
response and has a10s socket timeout per request, with no whole-request progress
state/cancel integration in this adapter. Suggested follow-up is to reuse the
existing request lifecycle/progress/cancellation contract and isolate late
responses by identity, not impose a new arbitrary whole-inference cutoff.
Submitted mask data is already protected by explicit source matching. Physical
input scenes may still be semantically ambiguous; no learning/admission follows
from a valid hash. No automatic integration with running Panda trials, and
cross-body tool numbers/calibration are not assumed equal.

### [Scientist][HC] S009 ended; S010 released after offline diagnosis

S009110root responses1950798tokens. First goal independently placed. Second
goal did lift blue cube48.233mm; at9.636s/7,19 it contacted prior yellow body19.
Absolute world target[0,0,.08] again includes horizontal movement. Worker
returned7steps186→193, payload collision/error/unknown, boundary unverifiable,
no confirmed stop. Original end locked/unknown preserved, no pickup failure
label and no stop/hold success claim. Model final text proposes a later lift
but cannot dispatch after isolation. No automatic replay.

Queued batch correctly stopped before S010. Diagnosis established an actual
episode-local collision and inherited unknown classification, with valid READY
rather than worker outage. Scientist now releases the previously registered
S010 in a fresh unique episode, unchanged29b8ab97 and --point-sheet, not a retry
of S009. It has independent scene, run ID and empty Memory. This administrative
release does not resume unknown state, change safety, or turn the single pair
into a stable causal finding. All future results retain this mid-batch pause.
S009 evidence results/S009-{closed-summary,second-goal-physical}.json. Monitor
review pending. No formal acceptance of unknown-classification changes.

### [Scientist][HC] Actual S009/S010 initial-input parity

results/S009-010-initial-parity.json records same config/source29b8ab97 and
byte-identical decoded initial dual images. A first direct equality assertion
failed: fresh snapshot/state/task event identities differ and native available
output25823/25824 differs by one token. Masking only those explicit identity
strings for offline comparison, and omitting output capacity, yields identical
request content. No online renaming, seed change, token padding or replay.
This confirms initial physical/image parity within this pair, not identical
model paths, single-factor causal purity or eventual point-sheet utility.
Subsequent histories diverge naturally. Scientist analysis; Monitor review
pending. S010 is live, first-generation launch failure preserved separately.

### [Scientist][H] Preserve unverified report context without clearing isolation

S005/S009 unknown receipts exposed only ValueError while the existing event had
reported_first=payload collision. Candidate ack_context retains the original
exception, command and status and adds an explicitly unconfirmed backend report,
bound to the same execution ID and original digest. No evaluator/target identity,
new measured state or execution permission. stop_confirmed remains None.
The new Session feedback projection cannot clear unknown, control lock or decide
physical success. Source/cross-execution mismatches produce no added report.
Actual two archived isolated receipts remain unknown after projection and are
not modified. results/S005-S009-ack-context.json and60 regression tests passed.
Candidate only research/r05-evidence; live S010 stays frozen29b8ab97. Actual
model comprehension or useful stopping/recovery remains untested. Any formal
safety/feedback-contract adoption still requires independent review. Scientist
implementation/offline verification, Monitor review pending.

### [Scientist][HC] S010 first placement complete before any sheet activation

Original22requests419533root tokens160steps, followup8.0s. Independent body19
free/opposed rise57.097mm, Y since high-59.626mm, final netY-52.235mm, table/
no-finger tail1.524s, drift0.094mm, withdrawal103.967mm. All are measured using
existing recovery_audit, original task response/receipt hashes retained in
results/S010-first-goal.json. No surface_projection event before followup, so
this does not evidence point-sheet treatment or benefit. Fresh per-session
IDs and one-token initial output capacity differ from S009; initial physical
images were identical. Second goal in progress, no full two-goal result yet.
Scientist execution/evaluation, Monitor independent review pending.

### [Scientist][H/HC] S010 interrupted by missing optional historical asset

S01053root responses1179401tokens. Native closure_history request at53
failed in r03b_keep.effects because r02_evidence/E/{base4102,read4102}
originals are absent from the isolated worktree. The final end locked=false/
unknown=false is a cleanup record, not a completed task. Process exit1 and
missing second-goal terminal answer take precedence over normal-looking end.
First placement evidence retained. No surface_projection event occurred before
failure, so neither positive nor negative point-sheet treatment occurred.
results/S010-engineering-stop.json. No re-run or resumed unknown execution.

Candidate catches only optional history loading errors at its existing read
boundary and returns historical-unavailable/not_started with dispatched=false.
It retains valid history and scope, original call-ID checks and physical guards;
no substitute historical values or silent empty success. The Agent can continue
other legal tools. Initial test fixture omitted source attribute (two fixture
errors), corrected fixture then62full methods passed. No new inference/physics.
Scientist code/analysis, Monitor independent recheck pending. Current two-trial
comparison is incomplete/confounded; future runs require new registered IDs.

### [Scientist][HC] End record is cleanup, not evidence of completed interaction

closure_status.py supplements completed_run with native intent/result balance,
current actual task boundary and answer after last native call. S009 has a final
answer and no pending native call but remains locked/unknown. S010 has a dangling
closure_history and no answer after current followup despite end flags false.
results/S009-010-closure-status.json. Process exit is explicitly None in the
ledger-only inspector; actual systemd exit1 is documented separately. No task
success or learning admission inferred. A test without start/task exposed an
index0/default-boundary edge; default-1 correction passed both focused tests.
No runtime mutation, new control or inference. Scientist offline verification,
Monitor review pending. This supplements old collected summaries without
rewriting them or treating unknown as confirmed.

### [Scientist][H] Point-sheet trigger was narrower than actual evidence loss

S01053requests:39capacity choices compressed history, but only one directory
paging event. Actual32/44 use Historical references;53 alone uses Historical
directory. Candidate had required the latter, so it missed earlier first-stage
compaction where surface receipts had already been removed. This developer
trigger condition limits treatment availability, not Agent willingness to use
evidence. Extend only the recognized existing historical-header forms; retain
same capture/state and exact original receipts, native count and original
4096reserve fallback. Do not add points to uncompressed arbitrary messages.
Actual old zero surface_projection event remains unchanged.65 regression methods
passed, including both header forms and current-source/mismatch/reserve checks.
No live model or physics yet. New pair must have new IDs, same repaired source
and matched task/scene; earlier S009/S010 remains incomplete treatment evidence.
Scientist implementation/tests, Monitor independent review pending.

Independent Monitor I01-P14 counterexample (late native result after terminal
answer) was reproduced exactly against2b54e54a, including its source SHA and
reported old output. Offline closure collector now separately exposes
`answer_after_last_native_result` and requires it for interaction completeness.
Late arrival cannot retroactively support the earlier answer. This still does
not prove receipt reached model input; exact next-wire binding remains separate.
Actual S009/S010/S011 classifications are unchanged in
`results/closure-result-order.json`; original reports/raw records are untouched.
Monitor contributed the counterexample; Scientist reproduced/fixed, independent
acceptance of the fix pending. No active S012 code, control or permission changed.

S03 optional `--plan-catalogue` candidate: explicitly exposes existing
Agent-requested preview records as historical data through plan_catalogue().
No mandatory query or per-turn catalogue injection, ranking, recommended pose,
new forecast, full freshness verification, geometry truth, execution permission
or control change. It reuses session.plans, existing inspect_plan and native
call/event/feedback identity. Original source state/capture and sampled estimate
remain separate from actual physical result. `same_capture` checks only those
identities, not the original complete execution-binding contract.
Default flag off; S012 remains frozen25d4b91a without it. Candidate follows
actual S012 PREFIX02 retrieval gaps, but causality/need and behavior benefit
remain unproven; existing recall is a competitive alternative. Archived reads
never clear unknown; original diagnostic isolation still hides this tool.
Four zero-integration tests verify copy/source preservation, changed captures,
empty/invalid data, original non-catalogue delegation and unknown state retention.
Independent acceptance and actual Agent uptake remain pending.

S03 diagnostic hand image65db1365-descendant: reuse existing
harness01.preview35.project with compiled hand box/mesh vertices and original
preview joints. Removed old schematic fixed pad dimensions/approach arrow;
no environment/body23/target ID from simulator in the projection. Full-hand
orange and fingerpad cyan outlines are unoccluded predicted geometry, not an
actual rendered hand, new camera sample or collision certificate. Original
images remain separate. A wrong preview/capture, start-joint mismatch or
complete-target/path mismatch is rejected as inconsistent drawing source,
without altering any physical action permission. Incomplete prediction is
explicitly marked, not promoted to a valid final pose.

`python -m rua_r05.plan_image_offline RUN results/S011/preview_counterfactual.json OUT`
rechecks every original input hash before generating the diagnostic. `OUT` must
be new; no replay, integration, inference or running-instance code change.
Three tests cover compiled dimensions, source/path negatives and the original
S011 source-preserving projection. Actual model delivery, interpretation,
physical benefits and optional online integration remain unimplemented/unproven.
This is a source-bound diagnostic image candidate, not a new action policy.

Optional `--plan-images` connects this derivative only when the Agent explicitly
calls plan_image(ref,camera). Original inspect_plan, direct movement, planning,
Workspace and all guards remain. The original complete preview-binding check
must match current state/source; stale previews remain inspectable historically
through the original tool, without new pictures claiming current authority.
Original isolation hides the new tool, unknown/read-only/outstanding execution
cannot generate a new view. Duplicate native calls remain rejected. This does
not reduce legal movement access or require use of the picture.

The exact generated PNG and metadata are archived under call-hash filenames and
bound to native request/result, source state/capture, calibration, current jaw,
compiled model and sampled path. An additional derivative-image message uses
the existing extra-image mechanism; it is explicitly not a new observation.
Four focused zero-integration controls exercise original parser/CLI, actual
PNG bytes to next-message encoding with a synthetic rendering stub, stale and
unknown rejection and original-tool delegation.98 total regressions pass.
Actual native full-session rendering/model delivery/uptake and behavior remain
unverified. S012 and queued D014–019 keep their previous frozen branches.

R05-I00 cross-body wrapper increment: optional openarm-semantic/openarm-body
selections package Monitor's exact runtime modules at fixed source hashes.
Default old entries and all5 native simulation kernels unchanged. Static setup
and115 applicable tests pass, six original Monitor image-dependent tests remain
unverified with preserved failures. See results/adapter-import/README.md for
commands, original contribution, missing assets and limits. No server/hardware
operation, rollout or inference was made; this is not multi-body acceptance.
