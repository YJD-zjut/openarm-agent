# R05 Monitor trials
M03-P01 2026-12-22 local isolated, python -m unittest rua_r05m.progress_test, stdlib request journal lifecycle and identity negative controls. No model or physical integration. Independent systemd launch, request/start/log/exit at R05M-jobs/M03-P01. Candidate has no HTTP/worker cancellation or resource-release proof yet.
M03-S01 2026-12-22 robot-04 GPU0 ordinary mode, frozen R04 worker wrapped by R05 worker at a49a9a2. Dedicated tmux -L rua05m M03-S01, existing 4B/processor verified by frozen native worker. Commands/config/source SHA in experiments-lite/R05M-M03-S01. Short normal request then independent long request cancellation, identity mismatch and disconnected query controls. No robot dispatch, no old request replay. GPU lock required. Cancel terminates this dedicated worker and requires new service ID before reuse. Physical stop remains unknown/not applicable.
M03-S01 check first harness failed on generated_tokens=None before worker first update; check.exit was incorrectly 0 due trap using date substitution before $? capture. Original log retained. Same pending cancel01 recovered by detached M03-S01-recover (recover.request/start/log/exit), no resubmit, mismatched ID refused, worker reaped -15, all cards at 6MiB and 0%. This is ordinary real model evidence only; thinking, cancellation during stalled prefill, repeatability, overhead and old tool regression remain unverified. check.py/recover.py archive the actual harness scripts, not a second execution.
M03-S02 robot-04 dedicated GPU0 thinking mode, new service and request identity namespace, corrected check nullable generated count and captured shell exit status. Inputs prepared/prefill_started denote entry to generate only, not completion of CUDA prefill. Status diagnostic age does not trigger cutoff. Real short completion, disconnected generation query, wrong ID refusal and exact worker cancellation. No robot integration. Existing old requests never replayed.
M01-P01 local isolated source RB81A original run, -m rua_r05m.evidence_check <run>, tests optional interval query and body measurement view. No model/physics, no privileged object states. Keep original prompts and body rights. New API only supplies caller-chosen interval indices; never a task-specific correct frame.
M01-P02 same original archive, fresh ID after P01 test fixture added/subtracted 1.0 to floating timestamp and failed exact-restoration assertion. Restore original float explicitly; production query unchanged. No new model or physical data.
M03-S03 next ordinary dedicated GPU0, fresh service ID, real long input to attempt cancellation while prefill_started. Diagnose uses request-bound SIGUSR1 faulthandler and GPU/process snapshot. Diagnostic age/stack only, never automatically truncates tokens or time. If first generation precedes operator observation classify as decode cancellation, not prefill proof. No robot actions, separate from short controls.
M03-P02 systemd local -m unittest rua_r05m.progress_test, callback uses only newly generated suffix instead of repeated whole-history GPU-to-host copy. Full end-of-request validation retained. Measure real paired outputs and timing in next actual service trial. No token or temporal stop.
I01-P01 local isolated -m rua_r05m.review_assets, Scientist fixed2003d63 assets.py original blob. Single writer reopen positive control, two pre-existing owners sequential stale-write negative control, no concurrency timing assumptions. No model/physics or edits to scientist code. Scope shared optional memory file, not per-run assets sole writer.
M03-S04 ordinary 4B same model same GPU0 paired short synthetic text and tool outputs, alternate baseline/observer order, CUDA synchronization before/after timing; first pair warmup separately reported. comparison_worker is diagnostic only and runs each fixture twice, no robot dispatch or old request replay. Observer partial IDs/finished outputs must match baseline IDs/choices/usage exactly. Do not generalize tiny paired overhead to long-context throughput.
M03 client integration candidate adapts existing Service/Native __call__ validator to POST submit then identity-bound GET queries. Same original profile/usage/revision validators, one submission per request, no global wait/token/round cutoff or automatic replay. Cancellation/failed service becomes unknown reply in old validator. Requires actual short-tool and failure-path regression before Agent use.
M03-C01 local existing Native client -> dedicated localhost19140 tunnel -> M03-S04 bridge/paired diagnostic worker. New synthetic report(value=7) tool only, no robot dispatch. Validates profile/revision/identity/token accounting/choices old reply validator through monitored submit/query adapter. Detached systemd client and SSH tunnel. Independent fixed ID, no auto-resubmit.
M01-P03 new source check RB81A sparse snapshots and RB32D original subscription records. Merge existing indices by caller-chosen interval, keep snapshot vs recorded_view and reference/revision distinct. Count exact original stream records, cross-run negative control. Does not prove all post-answer records existed earlier; runtime uses only already collected in-memory records.
M03-P03 local systemd unittest rua_r05m.bridge_test, explicit synthetic CPU workers and real loopback HTTP/processes, no model/GPU. Missing progress remains unknown/queryable, malformed output and wrong reply IDs rejected, duplicate/busy requests not dispatched, wrong cancel ID leaves worker alive, actual cancellation reaps worker and no future submit to dead worker. No automatic expiry; test polling readiness bounds are harness observations only.
M05-A01 independent OpenArm ordinary 4B, original E05 change task, optional time-window/embodied evidence views, original controller guards and native physics unchanged. Actual source run -m rua_r05m.openarm_trial R05M-M05-A01 change 19140. Same model service M03-S05 normal worker, request-bound progress, guard observes heartbeat separately and diagnoses stale progress after30s without cancellation/cutoff. All requests/actions selected by Agent. Stop original unknown, no replay. This is single monitored task, no expanded unattended batch.
M05-AUDIT01 post hoc actual M05-A01 run vs M03-S05 service original wires/results/request journals and actual image RGB. Reconstruct every partial token sequence, compare complete IDs, inspect window-index mention vs image delivery; layer archive with full file SHA. No inference/physics or relabeling old scores. M05-POST01 full remote second copy verified, M05-END01 all11 paired requests returned and idle own service stopped.
M01-P04 source-only same archived inputs, pre-action empty window must explicitly state index_as_of_sim_s and whether requested interval extends into future. This adds freshness evidence, not an event label or prescribed re-query. No changes to original M05-A01 history or result.
M05-A02 new R05N01 development layout blue cube with yellow-box distractor, target index only scene/evaluation; natural hold/report stability goal, no sequence/coordinates/tool choice supplied. Existing native contact physics/guards, no optical event, optional evidence APIs include query freshness. Real monitored ordinary4B service M03-S06 GPU0, guard observation-only. Exactly one new autonomous session, no retry-to-success or unknown replay. Post hoc physical scoring registers the scene separately without showing truth to model.

M05-AUDIT02 read-only original A02 vs M03-S06: nine exact client/service wires and replies, complete partial-token reconstruction, raw archive and SHA index. No optical event required in this task; unrequested historical frames are not task failures.
I00-P02–P05 independent actual shared38233fd Session parser using original S232 dual-preview response, no model/body/integration. P02 missing shared module, P03 missing root calibration, P04 missing unfetched Python blob; environment failures preserved, not attributed to implementation. P05 exact source/dependency fixtures complete and pass: dual preview IDs preserved, five mixed writes/refreshes refused, duplicate IDs rejected, missing snapshot refused. Original execution check.py retained, portable review_batch.py follows separately.

M04-P01 two development initial conditions R05N01/R05N02, native q0 config before initialization. R05N02 green cylinder/red distractor, right distal joint initial0.20rad rather than0. Initial bounds/collision checks and native450 substeps settling only, fresh dual observation; no grasp request/model. No runtime teleport or threshold/gain/guard change. A failed initial state remains failure, not moved to force success.
M05-A03 registered next single autonomous R05N02 hold/stability goal after P01 passes, existing ordinary4B monitored service M03-S07, new source/IDs and original guards. Agent free to choose action granularity and stop; no replay or prescribed viewpoint/point/sequence. Separate task and pose both changed, no isolated causal attribution.

M05-A03 terminal safety_stop at4.923s during mature composite alignment, before arm_contact/close. Five model requests complete and paired; original target block0 touched left finger, no replay or permission widening. M05-AUDIT03 exact five wires/replies/token journals archived. M04-P01 was initialization evidence only, never grasp feasibility.
M01-P05 read-only original body snapshots: preserve existing finger_slides_m in optional embodied view, deep-copy regression and all earlier identity/index checks. No new contact/holding inference or model/physics.
M05-POST03 read-only exact R05N02 complete config (including q0) validation and original evaluate.py metrics. Legacy grade rejects nonidentical config; do not delete q0 or modify old strict scoring to bypass it. Raw source originals/second copy, contact/solve-time diagnosis, no new integration or model.

M04-P02 actual NewTask.sim_class MRO and method source/hash check only. No simulator constructed, physics or model. Check overridden historical red-only backend association is not misreported as live root cause; persist all dispatch/arm_contact/move/step/integrate owners. Runtime allowed remains unknown unless actual record establishes it.

M04-P03 corrected P02 harness wrong class name General vs actual general09.Body; original method owners prove historical red-only backend association overridden. Zero sim/model.
M04-D01 new isolated developer deterministic diagnostic of known-terminal A03 prefix, fresh run/IDs, original R05N02 config. Trace.step only catches/re-raises original ValueError and writes live allowed/payload/active/stage/contact at stop. No permission/threshold/control/model changes. Explicit developer selected original index/destination, not autonomous sample, no recovery/retry. Retain unexpected success/failure without forcing outcome.

M04-D01 terminal1: original collision exception occurred, but diagnostic logging attempted JSON serialization of active NumPy center and masked original error. Preserve original run/log, no task success/permission-state claim. M04-D02 new developer initial state with logging center converted to list; same controls/guards, no model. Only logging serialization corrected.

M03-P04 zero-model stdlib guard negative controls. A failed /diagnose previously inserted dedup key before response and could suppress later same-progress diagnosis. Move dedup after actual diagnostic response; new request/progress independent, normal progress does not diagnose. No generation replay, cancel, token/time/turn cutoff or policy changes. Original actual S01–S07 unaffected.

M04-D03 new opt-in professional CartesianAlignment candidate vs D02 original known-terminal developer fixture. Reuses existing CartesianExit waypoint/native IK/planner method: XY and attitude at actual initial approach height before descent. Same registered q0/scene/selected tools, gains/permissions/contact protection unchanged, no model. All native path and execution checks retained; no fallback on waypoint failure, no authorization inferred. One new isolated deterministic test, success not forced; no task-policy default integration or original score rewriting. Source reference internal rua_f/exit_path.py; adaptation Monitor, no new external algorithm. Neighbour/offset and old-layout regressions still required before any autonomous adoption.

M04-D03 terminal0 diagnostic / actual body collision_stop remains. Added horizontal waypoint did not eliminate target-finger contact; do not adopt or generalize. M04-P04 original A03/D03 archived FK audit: actual qpos versus commanded ctrl joint FK, endpoint-line distances descriptive only, no integration/model; do not pretend joint interpolation promised Cartesian straightness or encoder FK is external measurement.

M04-D04 explicit developer Cartesian descent candidate after D03 failed. Reuse native IK seeded from each previous Cartesian sample, scipy SO3 interpolation, 5mm translation mesh parameter (not motion budget/permission), full original joint path check before motion and every native segment check. Same target endpoint pose, no altered gain/tolerance/contact/hold authority. No fallback or automatic retries. One fresh isolated known-terminal fixture, no model. All outcomes preserved. Candidate only; neighboring/offset/old-layout regressions and independent review pending. P04 zero-integration archived actual/commandedFK found about18/17mm endpoint-line deviation, not external tracking or proof original joint interpolation violated its contract.

M04-D05 new developer stationary-world control at same registered R05N02 initial config, no robot action/model. Original initialized controls maintained, 23614 native substeps after450 initialization matches D04 actual24.064s end; experimental matched duration only, not Agent resource cap. Original dynamics/protections unchanged. Compare object drift/no-hand evidence with D04, preserve any unexpected stop, do not label numerical versus physical cause without source evidence.

I01-E01 original fixed Scientist archives downloaded via authenticated GitHub, full commit IDs/size/SHA retained, no model/physics. I01-P02 independent stdlib tar original reconstruction, duplicate/path member checks, SHA compare to original per-file manifests, all S001/S002/S003 wire/reply pairing, usage, actual followup task per turn. No scientist verifier imported, no tar extraction/execution, missing data explicit; no independent physical score claim yet.

I01-P03 independent D005 original20-file SHA/bytes, NPZ step/run/capture identity, dual pixel RGB vs actual wire PNG and actual body state, original wire/reply SHA/usage, motion-return vs candidate-ready ledger; no models/physical integration or source verifier. Omitted originals explicit; pixel identity is not semantic correctness or useful Duplex proof.

I01-P04 independent original a11 aggregation, verify original fileSHA and time/order/error/25 scans per control step, body19/21 position/support/bilateral suffix statistics. Panda SIDE14/15 left,16/17 right inherited frozen protocol, not new OpenArm geometry. No Scientist score imported, no model/physics. Original recorded geometry fields not independently regenerated; target semantic mapping pending actual XML, no automatic task/learning eligibility label.

I01-P04 original a11 aggregation passed all3 cases. I01-P05 same original bytes add separately named reset vs last-init settled baselines; S003 max rise from reset56.469mm differs reported57.483mm, must identify baseline rather than silently rewrite metric. No changed evidence/thresholds or physical/model calls. Preserve P04 original output.

M04-D06 new explicit developer current-seed IK diagnostic, same R05N02 and original TCP alignment goal, native IK/one native move/guards/gains/collision checks. Only initial IK estimate changed from historical preview goal to actual measured current joints; no timed Cartesian slices or added waiting, no permissions expanded. Goal/old/new joint solution recorded. No model/default Agent adoption, no automatic retry, preserve all earlier failures.

M04-P06 read-only D06 original solved support/hand-force audit, phase boundaries and original table gaps, independently recompute signed world-Z balance from stored mass/velocities/timestep. No model/physics or threshold changes. Initial penetration and hand additional loading both remain; compatibility with payload support rule is not proof of exact original rejected pair.

M05-A04 registered one new ordinary4B autonomous continuous two-object development task R05N03: yellow box to existing registered zone released/withdrawn, blue cube lifted/finally held. Natural goal, no tools/sequence/coordinates beyond user-defined zone from existing task. Same original controller/guards, no local/split/Cartesian candidates. Model may choose granular or mature tools, observe/recover/stop freely. No global token/round/time cap or retry. Entire original interaction retained, stage-aware per-object physical evaluation must not label earlier legitimate target as later wrong object. ServerM03-S08 existing GPU0 confirmed idle, current guard deployed plus old verified model worker. Separate run/model/guard/user systemd, post terminal idle-only release. No new training/robot hardware.

M02-P01 separate feedback branch, optional execution_state read-only software guard registration/freshness, actual carrying/identity/task completion unknown. Preserve original action status/error/partial/unknown, add no task strategy/permission/owner truth. Five unit controls plus existing guard/progress/bridge regression, no model/physics. Original A04 source untouched and old evidence unchanged; no claim model benefit or default adoption.

M02-P02 adds explicit run_id/new_capture=False and query availability across zero/one/three operations and locked states. Same isolated branch only, original A04 untouched; no permission changes/model/physics. P01 fifteen checks passed before this identity completion, preserve earlier output.

M02-P03 isolated feedback original placement predicate transparency: current snapshot present, software payload registration, both pad contacts with registered binding. Same native backend.place conjunction, no private owner/target pose or physical success; explicitly after-call not reconstructed prior rejection. Necessary predicate not dispatch permission or whole feasibility. Exact missing-input positive/negative controls, no model/physics/A04 modification.

M02-P04 same-run/time/operation identity checked current existing joint/TCP encoder-FK body read joined to software guard feedback; explicit source/physical unknown, mismatch negative controls. M02-D01 one new original R05N01 native initialization450 substeps then only read calls, no actions/model or extra physical time. Validate query leaves qpos/ctrl/operation/snapshot/time unchanged and reads remain available under diagnostic locked flag without clearing it; restore flag. Candidate not on A04. No loaded-body efficacy claim.

M02-P05 actual optional-feedback multi-task constructor composition must preserve original MultiTask natural prompt/config/body/system/budget and every original tool, adding only one execution_state tool. No model/physics, 19 total related tests. Candidate explicit feedback_trial, no default switch or A04 hotpatch. M05-A05 planned separate source/initial state monitored ordinary4B GPU1, same task with optional feedback; baseline A04 running separately, no resetting/replaying its actions. Single developer comparison is not causal inference or guaranteed success, old results preserved.

M05-A04 terminal service_exception/OutOfMemoryError, 59 replies but only58 complete; no model final, unknown last usage. Original M05-AUDIT04 failed success-only assertion, not erased. M05-AUDIT05 new read-only original source audit preserves failed journal/error/no-choice/unknown usage vs complete token reconstruction; no inference replay. A05 had no model/robot run due S09 mismatched CUDA1/EGL0 startup check, readiness wait stopped and explicit startup-failure saved. No automatic reissue.

M03-S10 new ordinary4B GPU1/EGL1 deployment corrects S09 numeric selector mismatch; readiness M03-READY10 validates real bridge/worker proc env/profile/model/zero generation requests before trial. Original failed S09/A05 preserved, no old request replay. M05-A06 new optional-feedback R05N03 independent initial state after readiness verified, original controller/physics/permissions, same model/goal, no resource/time/token/round cap; candidate difference feedback only, no default integration. Single new task not causal benefit proof. Dedicated S10/SSH07/systemd END06, full archive terminal; no new model downloads/real robot/training.

M02-P06 new isolated errors branch from4df0117, proven A06 read ValueError gap. Explicit four existing observation-only queries can attach current guard/body to original error; no not_started/dispatched claims for entered handler. Any write/unclassified/RuntimeError still raises to original outer unknown handling. 22 tests expected, no model/physics. A06 fixed source untouched.

M02-D02 native new initial R05N01 fixture; compare actual EvidenceView stale snapshot exception with optional GuardFeedback same handler, unchanged time/qpos/ctrl/ops/snapshot/lock. Default450 initialization only, zero action/model requests, no extra integration. Separate errors branch; A06 source unchanged.

M01-P06 read-only archived OpenArm body measurements: independent named-joint mj_kinematics TCP vs original recorded pose, no mj_step/session restoration/model calls. Original A02/A03/D06 body records, preserve differences, no extrapolation Panda timing to OpenArm nor contact/camera synchrony proof.

M01-SAM01 school existing SAM3-71ca477 / original verified weights6d06f0a5, no download or installation. GPU0 dedicated tmux/lock, archived A02 initial D415 unchanged full image, preregistered blue cube and absent banana text. Reuse original sam35 eager FP32 path, thresholds .5/.5, preserve every returned mask, no display top3 cap. Request/source/image identity, per-forward start/end/timing/resource evidence; no robot, physical integration, policy task or inference replay. Positive/absence probes are estimates, not supervised truth. Short service-backend validation before any larger batch; original A06 GPU1 unaffected.

M01-SAM01 endedexit1 after first blue cube inference saved; second banana postprocess mask shape assertion failed, actual second raw scores/masks not saved, cannot count an accepted absent-object result. GPU0 process exited. Preserve failure. M01-SAM02 planned new ID same image/model/two queries to verify narrowly scoped empty-mask shape normalization and request progress result-field reset; save raw arrays before shape checks, never normalize nonzero-instance missing masks. No old ID replay or claim semantic benefit.

M01-G01 archived A02 original RGB-D plus actual SAM01 saved blue-cube masks. Reuse original vision.project native half-pixel backprojection and SceneEngine View.inliers/geometry unchanged. Explicit snapshot/run/camera/time/image/mask checks, no object truth, full dimensions/pose/identity/holding remain unknown. Independent wrong-source/mask/run controls, original files unchanged. No inference, capture, physical integration or collision update.

M01-SAM02 true exit0 two requests; blue cube1, banana0, raw empty shape[0,288,288] normalized only as zero-instance output to[0,480,640]. SAM01 second raw output remains missing, no backfill. M01-SAM03 registered immutable manifest before start: sixteen further queries on six full original images, three states/two cameras/pose and occlusion variation; no duplicate blue/banana from SAM02 D415. Existing GPU0 assets, own lock/tmux/progress, no VLM/physics; all raw predicted masks retained, no topK display limit. No segmentation accuracy or policy benefit claimed without evidence.
M01-G02 reuse existing Scene Engine visible geometry for all actual SAM02/03 outputs, including empty masks. Negative source/image/mask/time controls and original file identity, optional analysis overlays separate from untouched raw views, no automatic cross-camera identity fusion. No new inference/physics/actions.

M03-P05 optional R05_RESOURCE_OBSERVATION request-local allocator diagnostics before/after/exception around unchanged frozen generate. No cache clearing, reset peaks, synchronization, tensor copy, context cap or cancel rule; worker-lifetime peaks labeled. Metric/write failure must not replace original model result/exception. Four independent identity/error/no-mutation unit controls plus original guard/progress/HTTP regression, no real GPU/model/physics claimed until separately validated.

M03-R01 actual school CUDA observer fixture failed on first uninitialized-context missing allocator field; raw omission preserved, no zeros fabricated. R02 new ID explicitly initializes CUDA test fixture then allocates/deletes2MiB, actual current bytes0→2097152→0 with lifecycle peak retained. No model/physics. M03-S11 separate existing ordinary4B GPU0 native worker source a6fb8f5, optional R05_RESOURCE_OBSERVATION=1 only; one preregistered short text query, original template/model/generation/permissions. Dedicated tmux service/check, real request resources identity before/after, failure not rewritten; idle paired success releases exact owned bridge/worker. Not a retry of A06 or capacity/OOM solution claim.

M03-S12 preregistered diagnostic installed GenerationMixin prefill_chunk_size512 compatibility pair, identical original text/model/template/generation options. Baseline ordinary worker then same native input with only chunk size; no output/context cap. New short synthetic text~1k tokens asks READY; records full inputs/replies/token IDs/usage and exception, no robot/VLM task or old request replay. Independent tmux/GPU0 lock, original S11 source plus explicit prefill_pair; no default adoption. Candidate failure/different output retained, not a cognitive score. Multimodal support remains untested even if text passes.

M03-S12 true baseline830+2=832 tokens, candidate installed prefill_chunk_size512 throws Cannot use prefill chunking without a cache. Raw failure preserved, no accepted candidate output or OOM benefit. Dedicated bridge/worker idle+wire/reply checked and reclaimed after failed check, GPU freed; generic release reason text does not convert the failed model candidate to success. M03-C01 ID collision prevented by mkdir(exist_ok=False), original11:24 native-client test untouched. New C02/C03 synthetic tiny actual installed Qwen3_5GatedDeltaNet CPU layer seed731/input1x128x32, no pretrained inference: full vs64+64 difference0.1964967, firstchunk exact;64 then tokenwise cache continuation positive max3.87e-7/allclose. Installed branch only uses prior linear states for seq_len1. This is a compatibility counterexample, not a production repair or benchmark; no model source patched.

M01-P08 optional SemanticView segment_view tool + existing request-bound bridge SAM3 worker. Same current native snapshot/camera/RGB-D only, all returned instance masks with original SceneEngine visible geometry, explicit source/image/query/model/mask identity. No automatic capture, target/association/grasp point, object truth, action permission or default adoption; original body/prompt/tools/control unchanged. Five tests use explicitly synthetic RPC plus copied original archived frame, no inference/physics; unknown transport submits once only, query/model/source/mask mismatch reject, empty detection is not absence truth. Real worker/model test required separately.

M01-SAM04 dedicated existing SAM3 request bridge GPU2/port19042, matching verified weights, new independent tmux. M01-D01 native R05N01 initialization450 substeps then current snapshot two explicit developer segment_view queries blue cube/banana through real service, original qpos/ctrl/time/ops/snapshot/lock unchanged, zero action/VLM requests. M01-P08 prior31 tests passed; server request/source/model/raw mask and real visible geometry to be checked, not autonomous tool selection/benefit. SSH08 local19142 forwarding separately hosted; terminal/paired idle then release own SAM bridge only. Source frozen for this check, no old ID reuse.

M01-D01 actual e92eeea run85a23463a7174755a23bfbf06951d6a3 completed two real SAM queries counts[1,0], initialized time/qpos/ctrl/ops/snapshot/lock unchanged, zero action/VLM requests. SAM04 raw requests/replies paired and owned bridge1276950/worker1276951 idle reclaimed, SSH08 stopped. Original View decoder labels file capture historical=true even though tool checks current state; preserve original output, next explicit wrapper source recency clarifies same-current-stored-sim-capture (not new hardware exposure), no mask/geometry/inference change. M01-P09 repeat31 controls with recency assertion; no new inference/physics.

M05-A07 preregistered original R05N01 blue-cube hold natural goal, SemanticTask combines original NewTask with opt-in guard+segment_view. Same cfg/body/system/prompt/old tools and control/permissions, no SAM-specific hints, target point or prescribed sequence. Agent may use/not use semantic queries. Existing4B ordinary GPU0 S13 resources observer, SAM3 GPU2 SAM05, independent locks/tmux and one SSH09 forward, local user systemd; new fresh sim ID, no prior unknown replay. One development sample not causal benefit/ablation. Original OOM remains, no context/token/time/turn cap or default chunking. Exact source/runtime gets own frozen worktree; terminal model wire/SAM requests/physics/score and original denominator retained, idle paired own-resource release only.

M01-P10 independent errors branch incremental accepted SAM receipt run identity check: reject accepted run different from current native run before polling; existing source/image/query/model/mask checks retained. Concrete negative lacked direct acceptance-run check despite later payload-source validation. No A08 or SAM05 hotpatch, source/runtime fixed0df48c1 remains.32 related protocol checks expected, no inference/physics.

M04-P07 new R05N04 red narrow bar9x1.8x3.5cm plus old yellow distractor, same original body/control/guards/tools, natural hold goal only. Legitimately new physical shape; no no_patches flag or tool removal and no SAM hint. Narrow visible top may fall outside legacy horizontal-patch minimum span25mm, a known detector applicability boundary, not a reason to force a specific tool. First check actual config changes onlyobjects/shapes09 and original450 initialization+dual capture, zero model/action requests. No promise grasp feasible or SAM recognition, no permission/threshold changes, not a capability success sample.

M04-P07 preparation failed before creating a Sim: expected physical-field diff omitted legitimate fixture case identity. Actualdiff{case,objects,shapes09}, original failure kept, zero run/model/physics. M04-P08 explicitly validates newcaseR05N04 + unchanged goal suffix as well as only declared geometry fields; old/new both use existing non-E02 target0 path in tracking, not switching target/permissions. No detector/threshold/control change.

M05-A09 preregistered one natural R05N04 red narrow-bar lift/hold sample after M04-P08 real initialization/image check. Preserve original body/system/old tools/guards and optional execution_state+segment_view; no coordinates, dimensions, SAM instructions or action order supplied to Agent. New S14 ordinary existing4B GPU0, SAM06 existingSAM3 GPU2, SSH10, all independently hosted, no old ID reuse or unknown replay. New native run fixed source; no token/time/turn cutoff. Per-object sampled physical effect, original score, Agent judgment and tool selection separate; zero SAM calls is valid, one sample not causal/generalization proof. END09/POST09/AUDIT09 independent jobs verify identities, paired idle then reclaim only own services and preserve full raw second copy. Preparation P07 failure remains in denominator separately; this is not controlled semantic-benefit comparison.

M02-BODY01 preregister optional body_geometry Self query candidate after A09 terminal, no hotpatch. Reuse existing model/mj_geomDistance and copied MjData/current encoder FK; current TCP axes, current collision closest distance, original open.044/close.012 references and true joint limits. No object/task truth, action parameters, motion/permission or success. Actual native initialized R05N04 queries must preserve qpos/qvel/ctrl/time/ops/snapshot/lock/allowed/payload, cfg/tools/system/prompt/budget unchanged except optional query. Empty args accepted, unexpected args refused. Initialization450 only/no VLM/SAM or body action. Static geom distance not usable aperture or complete feasibility, old execution unchanged.

M02-BODY01 failed before Sim/model: abbreviated static-GAP launcher lacked project-root PYTHONPATH for deploy imports. Original failure preserved. New M02-BODY02 same frozen e3be89b tool, correct standard native runtime paths, same no-action initialization/query controls; not an implementation change or old ID retry. Actual outcome must come from BODY02 exit/log/audit, no assumed pass.

M05-A10 preregister new natural R05N04 sample same complete cfg/body/system/task/oldtools/ordinary4B/control/guards as A09, only optional body_geometry added. No hint about Self query, dimensions, grasp direction or order. S21 baseline original native ordinaryGPU0, SAM07 existingSAM3GPU2, SSH11独立托管. No delta-kernel candidate adopted, no schema change mixed in; Body native check passed BODY02 with original source. One new independent sample, not unknown replay or repeat-until-success; preserve all results and distinguish uptake/interpretation/physical effect. No token/time/turn cutoff. Full wire/VLM+SAM identities/resources/raw physics and postdecision scoring separated, idle paired cleanup and original raw second copy. This alone is not controlled causal effect.

M03-C04 isolated CPU tiny random layer candidate. Follow fixed upstream Transformers6829bfa6 convolution-context prepend + recurrent-state chunk continuation, translate narrowly to installed5.3.0 cache API with installed source SHA guard. Four preregistered comparisons include original C03 seed731/64+64, nonuniform chunks, batch2/grouped heads, kernel1 and following single-token decode. Keep legacy split negative, full positive, unchanged library hash; no pretrained/model/robot/GPU generation, no live service patch/default adoption or OOM success claim. Independent school tmux newID, raw sources/commit/results retained even on failure.

M03-S15 preregistered actual existing4B/GPU1 ordinary efficient isolated diagnostic pairs, after CPU C04 four cases passed. Text neutral list and same neutral instruction plus two original archived A08 RGB frames, one request each with one explicit baseline and one adapted512-chunk replica, existing model asset/native tokenizer/positions/config unchanged, no robot, no replay of unknown. Layer instance methods restored finally, initial installed cache created explicitly; all original payload/images preserved and hashed. Full pairs/wires/resources/progress and output discrepancies retained. Exact short token match is limited evidence only, not full model equivalence, OOM repair, generalization or default adoption. Dedicated tmux/guard, paired idle release ownbridge/worker, no inference deadline/context shrink.

M03-S15 terminal: text baseline830+2 normal, candidate initial cache and24 adapted layers then rotary position RuntimeError before completion; methods restored, full response paired/idle ownGPU1 freed. Two-image second test not run, not pass. Installed generic prefill slices position_ids[:,start:end] but model uses[4,batch,seq], and generic loop omits is_first_iteration for image forwarding. Do not promote C04 layer equivalence to full multimodal fix. Original error preserved.
M03-C05 preregistered lower-level alternative: original Torch chunk delta kernel receives complete q/k/v/g/beta, process temporal slices carrying existing float32 recurrent state; original complete convolution, vision, multimodal positions/masks, full-attention KV and generate unchanged. Six CPU random kernel contrasts predefine FP32 atol/rtol1e-5, FP16 .002, nonzero initial state, batch2/heads2/padded length and granularity17/64. No pretrained/GPU/physics or production adoption. All six results/failed row retained; no changing tolerances after output.

M03-S16 preregistered full existing4B text/two-original-image diagnostic pairs using C05 six-case validated original delta-kernel temporal delegation512 only. Full native generate/vision/positions/mask/KV/convolution unchanged, no generic prefill_chunks/cache wrapper. Explicit baseline/candidate each once, original token IDs/discrepancies/resources recorded, no robot or automatic adoption. DedicatedGPU1 newID, all prior S15 failure retained, own idle paired cleanup.

M03-S17 baseline GPU1 and S18 temporal-kernel candidate GPU3 preregistered separate fresh ordinary existing4B services. Each exactly one identical neutral repeated-list input19660 repeats (target~98K tokens, exact tokenizer count recorded), natural READY instruction; not an input/output/runtime capability cap. Same model/config/tokenizer/efficient backend; only S18 original delta kernel temporal delegation512, full input untouched. Compare true response/OOM, identity, full input hash, resource before/after/exception and worker-lifetime peak (one request each); no generated-token/time cutoff, no robot. Original S12/S15 failures retained. Both independent tmux+guard+check+idle-paired cleanup; unknown never replay, original OOM not cognitive supervision. Existing V100 cards distinct; no effects on A09. A successful neutral text does not establish same logits, arbitrary long vision/task or comprehensive OOM repair.

M02-P07 actual A09 first wire exposes operation-number description also on select_contact pixel/index integer fields. deepcopy(tools) retains shared leaf aliases, then after_operation description mutates unrelated aliased schema. Candidate detach only after_operation leaf before annotation; preserve schemas/required/control. Isolated synthetic shared-leaf tools_for positive/negative, source SHA and actual original wire excerpt; no model/physics/hotpatch A09 or capability attribution.

M03-S19 baselineGPU1/S20 delta-kernel candidateGPU3 preregister actual frozen A06 failed VLM request d60ba582d7e14678a4512e7f5cabb7b5 diagnostic replicates, no robot client or tool dispatcher. Preserve all122 messages/30 tools/images/native profile/temperature/reasoning, only new client_request_id/run_id; compare independent fresh services responses/progress/resources and original SHA. Prior failed VLM request not an unknown physical action replay; generated tool_calls saved never executed, original A06 history/score unchanged. One each, no time/Token/turn limit, all negative/unknown retained; idle paired cleanup. Candidate only temporal original-kernel512, original full multimodal inputs unchanged. Fixed single historical prompt is not autonomous task success or global equivalence.

M02-P08 preregistered original A09 close-rejection audit plus opt-in contact-reference feedback. Read original turn22/41 wire, receipts and selection records; cross-check actual Bound.owner/verified prerequisites. Candidate exposes only public selection presence, freshness and caller-center presence after a pre-dispatch close refusal; no privileged owner/geometry, no permission or inferred safe recovery. Original dispatch/control/association unchanged, no model/Sim/integration, no A10 hotpatch. Positive/negative controls include missing/stale references, absent/present center, valid-looking center still unverified, unrelated errors, unknown writes and immutable records. Candidate self-test is not independent adoption or policy benefit. Initial registration shell used unavailable python alias (exit127); corrected to python3, no test/model/physics ran.

M04-WORLD03 preregistered isolated developer-only physical diagnostic, not Agent trial/control repair: restore original D05 first saved qpos/qvel/ctrl/time (0.010s), original constant controls and exact model cfg; reconstruct remaining original 24.050s with native mj_step, baseline vs only cylinder geom condim3→6 with original friction coefficients. Same initial state and engine; no table/calibration/friction/control/production edits, no A10 interference. Original qacc_warmstart/full integrator state not archived, so baseline reconstruction error must be reported before causal attribution. Record full sampled geometry/contact dimension/load/rolling-torque and hand contact, preserve both outcomes, no benefit/unique real-world cause claim. Fixed duration is this diagnostic matching original evidence, not an Agent runtime budget. Independent systemd, new ID, no model, no unknown action replay.

M04-WORLD03 startup failed before any mj_step: missing OPENARM_SIM_ROOT, bimanual.xml absent in sparse worktree. Preserve exit1/log, zero integrations/model. WORLD04 new ID uses exact same world_contact_pair.py and original inputs, only restore standard existing OPENARM_SIM_ROOT=/home/yjd/evorua-sim-runtime as WORLD02. Same predeclared comparisons/interpretation, independent systemd, no other changes.

M05-EFFECT10 post hoc recovery of frozen A10 client evidence after transport interruption. Inspect every root reply, SAM source and mask, action, closure and pre-terminal physical sample. Preserve final request ad611972a7da44e88d23a7cd2063d6f4 as delivery unknown, no service replay. Separate independently verified server termination and client-side evidence. No model, integration or new score. Laptop user unit with fixed source and local raw archive. 
I01-P15 independent read-only S009 and S010 audit of bc649993 original archive SHA 5fdee1e826774b169d284072c1350eb401fe58649066563e7aadb96749239109. Verify every available byte, task switches, decision ledger and physical effects, including pre-contact lift and incomplete histories without counting cleanup as success. No inference or physical integration.

I01-P16 Monitor laptop standalone systemd, source 25d4b91/ff2b8db, compare original 29b8ab97. -m rua_r05m.panda_read_review <gitcache> <I01-E05 S009/010 tar> <5fdee1... SHA> <I01-P14 audit>. Check actual wrapped task event delivery, point query re-projection counterfactual against both compression stages and mismatch, malformed/missing optional closure records, temporal ordering and actual two ledgers. Zero generation, integration or dispatch. Reports under R05M-jobs/I01-P16.

M03-P06 Monitor, independent laptop CPU. Existing A09 48 service replies/ack/progress and 9 controlled identity, lost transport and late/failure cases in isolated copies. Compare original MonitoredService with opt-in BoundService, native accounting and record integrity. No server, generation, robot or retry. -m rua_r05m.session_binding_check <M05-AUDIT09/server/service>. R05M-jobs/M03-P06.

M03-P07 Monitor laptop synthetic HTTP worker process. -m unittest -v rua_r05m.lifecycle_test rua_r05m.progress_test rua_r05m.guard_test rua_r05m.resources_test. Include startup errors, idempotent status lookup, only matching cancellation, resource evidence and health metadata. No actual GPU generation, robot or remote operation. R05M-jobs/M03-P07.

M04-D07 Monitor local systemd isolated simulation, -m rua_r05m.measured_transfer change native. M01/M02/M04 paired observation diagnostic. Fresh E05 seeded yellow-box grasp and guarded place, unchanged original A01 geometry with optional dual recording from first capture. Developer uses selected patch, original API and caller-defined interval inclusive 1..5 sim s, retrieves all recorded window frames and hashes actual returned image bytes. Only original legal operations. Discontinue on incomplete/unknown writes. Zero VLM, no scoring or training. Raw runs/<new uuid>, R05M-jobs/M04-D07. Subsequent constant/other comparisons separate IDs.

Registration collision in a35e33c for history_delivery. Existing M01-P10 was protected by exclusive creation, no new process started, previous 32 SAM checks preserved. Corrected unused id below.

M01-P11 Monitor laptop systemd offline. -m rua_r05m.history_delivery RB16C=<original> RB32A=<original> RB32C=<original> RB81A=<original> A01=<original>. Match actual tool visibility, sparse frames, reference mention and full decoded pixels in original requests. Shared analytic 1..5 interval does not relabel original questions. No model or physics. R05M-jobs/M01-P11.

M04-D08 Monitor systemd, -m rua_r05m.measured_transfer constant native. Fresh paired control to D07, same seed, views, controller, read path and pose, no color change. Never retry an interrupted write. Raw simulation/runs/<id>, R05M-jobs/M04-D08.

M04-D09 Monitor systemd, -m rua_r05m.measured_transfer other native. Same as D07 except intervention on moved yellow box instead of stationary blue box. No event frame selected for a model. Separate new world, developer-only and no policy calls, no retries. Raw simulation/runs/<id>, R05M-jobs/M04-D09.

M04-D10 Monitor developer pose control. -m rua_r05m.measured_transfer change turned. As D07 with only the registered 0.20 rad right terminal joint initial posture (also seen in R05N02), pre-init joint limits, real planner and guards kept. New systemd and world, no unknown replay. 0 model, no forced continuation on failure. Diagnostic outputs as D07 and native runs/<id>.

M02-P09 Monitor independent laptop, -m rua_r05m.motion_hypotheses_check <D07 run>. Check new optional competing motion hypotheses on real D07 dual-view archive, mismatch/unknown/argument/cross-event refusals, original interface retention, no new physics/VLM.

M04-POST10 Monitor independent laptop, -m rua_r05m.transfer_review <D07-10 job paths>. Offline only. Before accessing independent physical traces, estimate visible patch centers and circumscribing half-diagonal from D415. For the same measured stream compare stationary, unconditional TCP-following, prior sampled bilateral contact, and contact plus geometric proximity. Test moved object and stationary neighbor, radius sensitivity 0.5/2/10, same and changed posture, final fresh D415 color-matched visible estimate when available. Match only exact pre-solve times, retain lag at end. No hidden oracle, future feedback, automatic action or success threshold. Evaluate physical effects on copies with original evaluator, compare paired trajectory hashes, D415/D435 projections on all developer-retrieved 1..5s frames. Raw indices under R05M-jobs/M04-POST10, no VLM/physics.

M01-P12 Monitor laptop systemd historical check. -m rua_r05m.window_review_check RB16C=... RB32A=... RB32C=... RB81A=... A01=... D07=... D08=... D09=... D10=... (full argv in job). Fixed 1..5 inclusive time query, both cameras, all snapshots and all recordings as separate sources, no oracle selection. Original default unchanged, opt-in output exact PNG checks, wrong digest must not return partial images. No inference, dispatch or physics. R05M-jobs/M01-P12.

M01-CL01 Monitor independent laptop systemd, original local RTX 2060 / existing offline perception environment, -m rua_r05m.offline_clip <venv Python> <unchanged CLIPSeg weights d00ca85..> <M01-P12> 267b6bfd3fac7ddd98e72ce31910dab5416d4d5cb0e6c541508c25ac98554165 cuda:0. All 146 occurrences from 9 archives (128 exact unique PNGs), one batch per distinct image with blue cube, red cube, yellow box, banana. No overlay, cropping or oracle. Fixed clipha interpolation, original segment .5 and connected area 20 as measurement conventions only. Compare spatial correspondence with fixed initial surface projection and simultaneous RGB-D, include changes to other object, missing and occluded evidence. No policy inference, training, new weights, outside network or physical executions. Raw logits, masks and rows under R05M-jobs/M01-CL01.

M01-V01 Monitor isolated local post-processing only. -m rua_r05m.optical_visibility <M04-POST10>. Recover geom buffers for all 128 D07–D10 registered 1..5 s stream packets only on exact physics clocks and bit-identical original RGB, depth and camera transform. Compare initial patch projection to target, occluder, background. Original MJCF, private MjData, mj_forward/render only; zero integration, inference, planner or policy dispatch. No rendered output sent to model. R05M-jobs/M01-V01.

M01-CL02 Monitor local offline -m rua_r05m.clip_evidence <M01-P12> <M01-CL01> <M01-V01>. Verify submitted packets and masks, projected identity, unoccluded color, any-vs-target red overlap and negative banana over all eligible frames. Do not impute visibility or assign scores to missing packets. No additional generation or integrations. R05M-jobs/M01-CL02.

M01-V02 Monitor local only, -m rua_r05m.render_order_check <D07>. Diagnose failed V01 bit match at paired 1.2 s. Fresh, repeated, preceding opposite view, and original ordered camera history with unchanged state/renderer. Preserve V01 discrepancy and exact reporting. No planner, model or integration. R05M-jobs/M01-V02.

M01-V03 Monitor local systemd -m rua_r05m.optical_visibility <M04-POST10> geometry_only. V01 strict re-rendered RGB identity failed at 1.2 s. V02 reproduced non-identical RGB even with original camera sequence, maximum difference 1 there. Preserve strict failure. Separate geometry-only test requires exact pose/state, original depth bytes and original exposure SHA. Report re-render deltas without RGB tolerance, derive independent analytic initial-blue box ray distance and geometry-buffer identity. No replacement frame or policy input, no physical steps. R05M-jobs/M01-V03.

M01-CL02 preregistration clarification before launch. V01 could not supply masks. Use M01-V03 only for offline geometry provenance, original CL01 receipt still must match original RGB exactly. Unavailable geometry is missing, never a model failure. Keep original thresholds and requests.

M04-H01 Monitor laptop independent systemd archival only. -m rua_r05m.transfer_pack <R05M-jobs> <simulation/runs>. Verify every original D07–D10 manifest byte, select original config/physics/operations/contacts/stages/developer_calls/stream/fixture/intervention plus unmarked dual-view 2.2s PNGs. Verify archive bytes against originals before publication. Full RGB-D, solver and weights remain external. Zero generation/integration, no new score or policy input. School backup unverified while unavailable.

I01-P17 Monitor laptop independent offline original-evidence review, -m rua_r05m.paired_successor_review <I01-E06/paired12.tar.xz> <handoff.json>. Fixed archive SHA 8ef11e959a6d91928f157944c26f3c9c96f540eb25e629284de18f9d33c8f069, source c36b75bd includes D074–079 and six matched None records. Independently restore PNG references, validate all archived file hashes, check actual model calls/usage, image pixels, capture/send/ready/control handoff clocks, dispatch identities and actual physical displacement. No Scientist verifier imported, no inference/integration or action replay. Missing full XML and omitted files stay unverified. Wrong hashes/order/cost negative copies never change originals. Independent systemd with unique ID.

I01-P17 failed in independent verifier while enumerating its reconstructed in-memory dictionary, before episode analysis; raw originals unchanged, zero model/integration. I01-P18 uses a snapshot of manifest items, otherwise unchanged preregistered inputs/checks. New independent systemd identity, no replay.

I01-P18 independently found verifier incorrectly expected no contact events. Original successful close/carry segments record permitted local finger contacts, first anomaly remains null and errors empty. Preserve P18 failure. I01-P19 retains original events and reports their count, requires original error and first-anomaly checks rather than equating any contact with failure. Other source inputs and checks unchanged. Zero generation/integration, new systemd identity.

I01-P20 Monitor laptop independent read-only S005 original terminal audit. -m rua_r05m.s005_terminal_review <I01-E06/S005-originals.tar.xz> <S005-manifest.json>. Verify SHA 03f63ccb25da1e3629ab33904ac138bc7951513962e9235a30139e31bd2cd966 and every original member, closed ledger order, actual XML body names, task-boundary target motion with opposing finger samples/no support, first payload collision pair21/19, original command/identity and unknown stop receipt, raw419–421 wires/responses. No Scientist verifier imported, no model calls/physics/score changes. Missing earlier model wires/full state or independent stop remains unverified. Independent user systemd unique ID.

I01-P20 first independent audit failed on multiple sample records sharing one unchanged state ID, before effect computation. Preserve failed evidence. I01-P21 uses only preceding records, verifies all repeated body states identical and selects their last reference; does not use later snapshots. Also follows explicit execution-to-decision link instead of assuming event adjacency, and compares ordered execution/revision tuple. Original archive and checks otherwise unchanged. No physical or model rerun, new systemd ID.

I00-P11 Monitor independent static shared-adapter provenance audit. -m rua_r05m.integration_source_review <existing gitcache> c36b75bd196dfa7930a3094e49eb11211e9cafc9. Compare actual imported Monitor module bytes and hashes against claimed fixed originals, five body kernels and explicit adapter MRO. Compare current later Monitor implementations without assuming all candidates integrated. Zero runtime imports, models or physical integration. Unique user systemd; static evidence only.

I00-P11 source retrieval was waiting on a GitHub TCP SYN before any module import/episode execution; Monitor stopped only this read-only audit unit. Missing exit is not success, stop.json preserves exact observed unit status. I00-P12 uses read-only existing Monitor Git object database as alternate and disables lazy fetching. Same fixed Scientist tree, manifest, original blobs and checks; no network, runtime imports or physical/model work. New user systemd ID; missing source must fail rather than be fabricated.

M02-D03 Monitor local independent systemd native assembly diagnostic. -m rua_r05m.views_native_check. Explicit ResearchViews combines original Self/SAM wrappers with optional original-pixel window and recorded motion hypotheses plus pre-dispatch contact feedback. Compare both original natural task declarations/config/system/budget/tools; initialize one fresh R05N01 with original450 substeps, query same-state body/history/pixels and one missing-reference close that must never dispatch. Invalid control/negative radius schema cases. No SAM/VLM call, no action or physical advancement beyond original initialization, no hidden plan or service starts. Preserve all initial failures and raw output; not autonomy or cross-body behavior proof.

M01-P13 Monitor independent offline original S005 packet and model contract check. -m rua_r05m.packet_clock_review <I01-E06/S005-originals.tar.xz> <S005-manifest.json>. Verify raw186.npz and actual419/420 wires by originalSHA; align returned eef and hand geometry to same-execution independent preintegration TCP records, retain packet clock vs FK sampling separation. Check original absolute-world description and actual unknown receipt delivered. No model/physical step, correction, rescoring or current-source inference. New systemd ID.

M05-REC10 Monitor independent systemd original A10 read-only recovery after 2026-12-23 SSH reachability confirmed. -m rua_r05m.late_service_recovery evorua <originalA10run>. Fixed old S21/SAM07 identities/PIDs, query GET / and exact original ad611... request only, copy original service records, reconcile all45 VLM and1 SAM requests, actual partial token IDs and source masks. Late complete service result remains client delivery unknown and is never dispatched or appended to old Agent. No POST, new generation, physical integration, process start/restart/release or score changes. Preserve transport/record failures. New unique local job.

M05-REC10 stopped before copying or querying any model request because frozen A10 bridge lacks the newer optional root deployment field. Preserve exit1/health capture, zero generation/physical work. M05-REC11 uses original pid.json/ready bytes plus actual /proc bridge/worker command and start identity, all per-request original identity checks remain mandatory; do not hotpatch old service or relax BoundService. Same read-only recovery, new independent systemd ID.

M05-REC11 copied complete original service trees then failed because old token rows lack embedded identity. Originals bind tokens by request-directory, full identity event ledger, and exact complete token-list match. M05-REC12 preserves and declares this scope, verifies every full event identity and row offset/partial flag, and still checks embedded identity if present. Reuses immutable REC11 mirror (no redundant network copy), rechecks current GET health/process/request state, never submits/replays. Original unknown and failures remain, new systemd ID.

M05-ARCH10 Monitor independent systemd preservation after server connectivity recovery. -m rua_r05m.archive_original_runs evorua /data/vla/YJD_rua/experiments-lite/R05M-LOCAL-ARCH01 <registered original run specs>. Only byte-exact originals for A10, M04-D07–10 and M02-D03; actual source/run identities retained. Local manifests and remote SHA256 reread, unique new archive directory, no deletion/overwrite of old copies, no models/physics or regenerated scores. A10 oldPOST10 manifest163 files independently matched before this job.

M03-REL10 Monitor independent systemd original resource release, -m rua_r05m.retire_original_services evorua <M05-REC12>. Original45 VLM+1 SAM completed replies independently recovered/paired first. Check original process birth times, PID manifests, command roots, ready revision, every owner/identity and current idle before SIGTERM only the original bridges; their original child lifecycle applies. Verify both original process pairs absent and GPU release. Do not touch any other user's process, start/restart service, dispatch late output or alter client unknown. Ten-second verification polling concerns process retirement, not an Agent/model budget. New unique ID, preserve any partial release status.

M03-S22 Monitor server dedicated ordinary4B existing weights on currently idle GPU0, new tmux -L rua05m S22/guard and service R05M-M03-S22 port19040. Frozen base open_worker.py/native21 assets reused, only current monitored bridge/worker/guard/resource files copied and hashed. Original attention/precision/mode/control not changed; no delta-kernel by default, no long Agent request before real BoundService check. Latest resource probe shows others onGPU1–3; do not touch them. Original S21/SAM07 pairs already completed and released. Deployment manifest and actualready/proc/start/cgroup/logs required; resource reservation only, no generation until P08.

M03-P08 Monitor independent systemd actual new S22 short ordinary4B check through explicit BoundService factory. Wrong GPU manifest must fail before submit; one real natural READY request with original native available-context calculation (no max_tokens override), actual journal/identity/progress/usage and native acceptance plus idempotent GET result. No physical body or tool dispatch, no retries of unknown, no long or thinking inference claim. Deployment-file/request-journal optional factory leaves old client default intact. New unique local ID, server/forward independently hosted.

M03-S22 failed at original native-feedback parser location guard before model loading/request submission because deployment copied open_worker.py without its sibling native_boolean_worker/native_feedback modules. All old guards preserved; bridge and worker actually exited and GPU0 freed. Do not reuse S22. M03-S23 is new ID, same intended worker/model/options/site-bound validation, with original S21 top-level helper files copied byte-for-byte as a complete dependency set. New process/ready/source hashes required. P08 pre-generation amendment targets S23, no model trial occurred on S22. SSH12 independently hosts local19143→school19040 only after fresh service registration; no old-session replay.

M02-P10 Monitor local independent systemd zero-model/zero-Sim check of pass-class extraction OptionalViews and ResearchViews. -m rua_r05m.views_config_check. Verify the same original two natural task declarations and all three existing E05 optical condition task/config/system/old action schemas and budget. Only optional new tools/window fields differ. No added robot stages, plan, coordinates, success prompt or runtime limit. New uniqueID.

M01-SAM08 Monitor school independent tmux SAM08, existing SAM3 same weights/code/FP32 and loopback19042 on GPU2, which is now shared with an existing colleague process. User previously authorizes shared GPU use; do not touch other work. Retain own GPU lock; replace old exclusive <100MiB occupancy deployment assumption with available-memory preflight >=16384MiB, against original own service observed~8GiB, not an Agent inference budget. Record actual occupancy and identity/ready before any query, no new model download. No SAM query until a new registered Agent independently elects it.

M05-A11 Monitor new natural E05-change task as in original A01, explicit OptionalViews plus site-bound client and request journal. Original body/system/task, composite/direct actions, optical interval and all control/guard/settings remain. Newly available voluntary window original pixels, retrospective hypotheses, Self, SAM and pre-dispatch feedback are registered together; not a one-factor causal contrast. No recommendation to use a tool, frame, timing, coordinates or sequence, no hidden correct frame. Agent may choose any old or new tools or stop. Same original4B ordinary and attention, no delta-kernel/default change or Token/time/round cap. New isolated world/run, never continue oldA10. Start only after actualP08 and P10 checks plus current services/zero-work and physical pending state preflight. Local independent systemd with server tmux dependencies, raw/result postprocessors after real terminal; failed/unknown writes never automatically replayed. Not a claim of autonomous benefit before actual results.

M01-P14 Monitor independent offline post-terminal A11 availability audit. -m rua_r05m.window_availability_review <A11run>. Restore only original stored observations/body/operations/time, use actual original round1 schema and verify every actual request retains legal observation/window/archive tools. Independently distinguish original pre-action empty recorded_view query from final snapshot/all lookup of same1..5 interval, compare PNG/RGB bytes and original input pixels, index-delivery turns. No new model/camera/physics/dispatch or original-history modification; unmarked originals separate from analysis. This is lawful availability evidence, not retrospective Agent use or unique failure cause. New systemd ID.

M01-P15 Monitor independent systemd zero-model/zero-Sim comparison against actual A11 round0 wire and full config. -m rua_r05m.description_check <A11run>. Correct only OptionalViews inherited sentence about no automatic motion-frame storage to clarify no continuous subscription vs possible sparse controller snapshot and distinct sources. Keep task, tools, every other system sentence, body, guards and budgets byte/structure-identical. No specific frame/time/camera/colour hint, mandatory query or task sequence. No claim this ambiguity caused A11 or correction helps behavior.

M03-S24 and M01-SAM09 Monitor new independent server tmux instances with same complete S23/SAM08 source/dependency/model/options and originalGPU0/sharedGPU2 available-memory preflight, new identities/ports as old instances were fully retired. No old run/service restart. Actual ready/proc/source/hash and original same implementation checks before any natural Agent. New dedicated SSH14/15 forwards, no model downloads.

M05-A12 Monitor one registered natural task replication after P15. Exactly same original E05-change task/body/tools/protection/models as A11, only neutral observation-source system wording changed; fresh world/request/service IDs and possible normal backend variation disclosed. Agent freely chooses actions, source filters, observations or stopping. No need to use a tool or achieve target; no forced first failure, no Token/round/time cap. One new trial, no automatic retry or extra success-seeking repeats. Evaluate physical effect, actual index/pixel delivery, evidence use and unknown separately, preserve all outcomes. A single changed result is not causal proof. Independent systemd and fixed source; same post-terminal raw/hash/audit/release protocol.

I01-P22 独立核D096原派发/返回/第15帧、实际review函数AST离线正负控，拦截HTTP，零模型/积分；既有1.6MB原包不重传。

I01-P23 S016原完整包独立逐pair几何/body映射、guard与模型wire送达、成本/物理效果；零模型/积分，不调用科学家score。

I01-P24 P23原工具回执含receipt包装字段，初核脚本KeyError保留；P24依原wire解包并核完整receipt相等，不变原证据，零模型/积分。

I01-P25 原P24完整相等因工具层新增original_move/resolved_frame失败保留；逐原字段保持相等，另外两字段严格匹配原模型实际参数及坐标契约，不删改原回执。零模型/积分。

I01-P26 S017/D093–94原58/77项完整包独核，实际p4送达/执行、接触与前47步逐字节，零模型/积分。

I01-P27 D097完整60项原件独核来源/响应SHA、捕获派发返回就绪和主wire反馈读取，零模型/积分，未以服务并行等同实际利用。

I01-P28 P27将review挂接时刻误同控制输入开始，时刻对账失败保留；P28分别记实际step11 input和review_attached，不放宽容差，零模型/积分。

I01-P29 S018原86项包逐调用身份对账、实际中断实收与后继last_receipt查询错误/分页，零模型/积分，不改单次结果。

M02-P11 复用现有OpenArm get_operation_status：A12原五操作/22wire，实际invoke AST只读复读、越界拒绝/dispatch禁止，零模型/积分；不新增工具。

I01-P30 D086–091实际六原请求/响应SHA、父S016原请求、重复组/末工具诊断变量及动态max_tokens；零模型/积分，只核单状态查询。

I00-P13 固定共同0146111实际OpenArm BodyTask导入/原生查询，预核19共享文件，标准450初始化子步后零任务动作/模型/SAM；保留原控制保护。

M05-ARCH13 I00-P13原生初始化/查询原档学校第二副本，原run不改，复用archive_original_runs逐SHA；零模型/任务动作。

M05-ARCH14 ARCH13复用旧归档根触发exist_ok=False而失败，原件保留；ARCH14新独立远端R05M-LOCAL-ARCH14目录，不覆盖旧归档，逐SHA核。

I01-P31 D103–105原输入原样及追加system archive元数据与实际响应；D107/108完整67项包同前10trace、右指篮子接触/守护，无新增模型积分。

I01-P32 固定d3a43e54方向候选独核：原1001范围数学正控/域外反例、D109110原指令与Servo/接触/回执，无模型积分，不改控制。

I01-P33 P32原clock只从step10边界后开始而缺sample10，原初包0.npz实际steps10补初始测量；失败保留，未放宽指令比对容差/改原件，零模型积分。

I01-P34 D098–101四原wire/response、同模型双图payload/原Low复用、费用与原记录HTTP时长核，零模型/积分；字词不作视觉真值。

I01-P35 S019原87项+D113114原79项：实际p15提示/回执实收、掌碰和无提离、15零偏航及两分支前47trace同/空手到位，零模型积分。

I01-P36 P35把悬停后15次新预览当全程总数而断言失败保留；原wire总16/悬停后15分列，不改原计费或证据。零模型积分。

M01-P16 既有A12档案仅历史只读provider预检：原四query/schema复用，禁动作/跨run，原档SHA和时点/存储不变，无模型/物理。

M01-P17 P16复用完整OptionalViews错误路径触发需要在线planner的GuardFeedback，失败保留；P17只复用WindowReview既有历史query，不虚构planner/body状态。四schema逐A12实际wire核同，零模型/物理。

M01-P18 P17因WindowReview经MotionEvidence仍继承GuardFeedback而错误分支需在线planner，原失败保留。P18直接委托原collect/SnapshotArchive/embodied纯历史读取函数，schema不变，不构造假在线状态，零模型/物理。

M01-A13 单次原档自主取证新ID已按protocol/M01-A13.md登记，仅准备，P18通过后仍须新S25真实就绪再运行，不恢复A12/不计机器人自主成功。

M03-P09 科学家I01-M03跨服务取消回执身份反例候选：两个真实HTTP/合成CPU子进程同request，错identity取消不杀、正确取消完整身份/幂等；既有ID-only兼容，不部署学校/模型积分。

M03-P10 原四bridge真实HTTP/CPU故障回归，核ID-only旧调用兼容、错误响应、挂起取消与正常已终态拒取消，无GPU/模型。

I01-E21 固定科学家001b4a1a七包140原件独立下载/逐包及成员SHA核/安全解包，持久job，无模型积分，不调用check.py，不代科学结论。

I01-H02 按科学家请求打包A11/A12既有最小原件：首查询wire/response、末答、calls、未标注区间原图、原物理摘要/窗口，不重跑模型/积分。逐成员SHA回读。

I01-P37 001b4a1a已核S015最小包原ledger/a11/指定close-lift-carry-lower/unknown实收，沉降初始基准与首次样本分列，零模型积分。

I01-P38 P37错误要求后继任务重复current_user_task事件，原断言失败保留；P38核实际33.wire用户任务送达及unknown后无dispatch，不虚造登记。零模型积分。

I01-P39 D080–085与两个真实父wire独核SHA/实际closure调用/受控变量/同输入行为差异/成本，零模型积分，不把记忆内容当收益。

I01-P40 P39错误假设closure回执紧邻assistant而漏同批其他读回执，失败保留；P40按真实call_id向前绑定原assistant，其他变量/原件不改，零模型积分。

I01-P41 P40把原hand_relation误记hand_geometry导致负断言失败保留；P41核真实工具名hand_relation，实际未派发动作、不改原输出，零模型积分。

I01-P42 S011–014四原件首终答窗口按原已回执execution身份独立划分，逐body实际物理/后继状态分列，指定wire哈希费用不冒称全模型成本，零模型积分。

I01-P43 S012原高位后Y/最终初始Y两基准分列、body21真实提离及285world绝对schema/unknown实收，零模型积分，不改原评分。

M03-S25 新学校普通4B/GPU0及SSH16供唯一M01-A13原档诊断；新source全hash/ready/原PID出生/零wire核，取消身份候选仅bridge改变，其余原worker保持。

I01-P44 七包内S011–015指定原响应工具是否实际开放、call_id原ledger与已交下一wire字段一致/缺测分列，零模型积分，不以selected包推全送达。

I01-P45 S021原40项包核compare_rolls前四原tools开放但未选、p1实际派发/5轮实收、掌篮33/20/无目标提离，不以非选判工具无用，零模型积分。

M01-ARCH15 原A13现有完整紧凑模型/服务raw包学校新目录第二副本SHA回读，不重跑模型/物理，不覆盖旧档。

I01-E23 S022固定7ca4a655原subset与originals.sha256独立下载、安全成员/逐SHA核；明确子集而非全备份，零模型积分。

I01-E24 E23因originals.sha256仅覆盖run而包另含job/log/memory失败保留；E24明确这些仅Git包绑定非原manifest成员，逐项原SHA核其他成员，不伪称全原SHA。零模型积分。

I01-P46 S022原117件包独核：按派发身份分黄盒首答/蓝块61后撤手前缀/91再闭碰撞，64/65九历史摘要实际入wire、unknown送达/后继只读及100请求成本，零模型积分，不择前缀替终局。

I01-P47 P46把多个同桌接触点links=[1,1,1,1]误当无桌支撑而失败保留；P47按支撑对象集合核，不改变接触判据/原物理/评分。零模型积分。

I01-P48 P47原control已含init而重复加10导致资源断言失败保留；P48显式分init10/自主274/总284及7100扫描，全部原件/原评分不变，零模型积分。

I01-P49 固定2aea81f D117–126十原wire/response独核，历史变体逐原64/65构造对账/图像重复字节及两臂标签变量/原30wire缺测/费用，零模型积分不判行为收益。

I01-P50 固定2edc924b D116全文件AST差分仅说明/能力声明，原point提取以真实MetricView/pose+合成RGBD双视角差分、旧快照负控，原S022已供wire/preflight SHA/实际schema矛盾限域；零模型物理，不重跑科学家148测试冒称全验。

I01-P51 D127–134八原件独核：原100输入允许变化、65九真实历史摘要、四原已有图可解码、配对输入唯一变化/同限、提议与费用；原30/63/81未供分列，零模型物理。

I01-P52 P51误将4个不同PNG当成4个图像entry（原当前双图+历史两对共6entry/4独特PNG）而失败保留；P52区分总entry与不同像素，不改原图/原输出。零模型积分。

M03-C26 既有学校4B一个真实decode后错身份拒取消/正确取消/诊断/幂等/自有worker显存释放原始证据验证，按protocol/M03-C26.md，独立远端tmux，零物理/不重发/不扩模型资源。

I01-P53 在P52已有原件上补D131/133追加10/11条边界逐原ledger先后/执行身份/实际body字段核，不调用科学家投影器，不证明未提供的原81请求或各旧回执已送达。零模型积分。

M03-P11 真实C26末回执消费者check_progress纯回放：保留state/progress正确但cancelled完整identity变异及缺失是否被接受，候选修复前预期暴露9反例；不声称服务器错杀，零新增模型/物理。

M03-P12 在P11真实原取消正控及9篡改反例上验证BoundService cancelled身份局部候选；只补完整已接受identity/request_id绑定，合法C26终态仍可读，无新增模型/物理、不改ID-only旧server兼容。

M03-P13 cancelled绑定局部修改后，复用P06原A09已完成48回执的BoundService原输入/usage及8传输异常回放回归；不发新模型/物理，不将候选自测冒称独审。

I01-P54 6d013181科学家补原30.wire，按原manifest/preflight/任务起点state及D124/125/128/130实际图片字节独核，补件不重跑不覆盖原包。P13实际为48原回执，登记44笔误修正，不改原成本。零模型积分。

I01-P55 固定bd46c86 D135候选仅GeneratorExp节点AST差分及28实际-I -S独立CPU子进程正负控/RPC假读协议/惰性不自动派发；原S023在跑代码不动，19条拒绝未供原wire不代签。零模型物理。

I01-P56 固定67f97e1 D136静态/已交诊断输出限域核：SimpleNamespace漏supports_world_delta而30读回执均旧说明，原55wire/response22npz未供不代实证；不运行科学家replay.py，不推数值错误/行为失败，零模型物理。

I01-P57 固定93680ec原89wire/ledger-prefix独核当前goal两边界/19实际预执行拒绝，preflight不代服务/模型收取；原55记账code对D136声明测量JSON运行3独立child，元数据修正不改该程序结果，不代原22RGBD重算。零新模型物理。

I01-P58 P57错误假设delivery含turn字段失败保留；P58依原delivery.wire逐最近preflight身份配对核88回执，不把89preflight当送达。其余原件/程序回放不改，零模型积分。

M02-P12 新M02-A14非接触自然Self/World判断纯setup差分，原R05N02全部接口/配置/保护/预算不变仅任务不同，无模型物理。
M02-A14 按protocol/M02-A14.md单次新任务冻结，独立原生初姿/绿柱，合法观察运动自选；新服务/就绪前不发请求，不修原成绩，不作为共享入口已集成。

M02-P13 已终态A14原模型像素/实际Self回执/工具开放但未选/复合兼容范围来源/2请求成本/零派发/被动follow/严格释放只读核，不自动评分模型推理或补旧抓取分母，零新增模型积分。

M02-P14 A14真实36–78复合兼容范围被当硬件开口的反例后，只澄清OptionalViews工具说明；与冻结A14实际0请求全工具/Schema比仅一description变化，原冻结0fb/原成绩不改，零模型物理，候选交独核非自动生产采纳。

M02-P15 P14把setup声明与原实际tools_for注释后的schema直接比而失败保留；P15按原A14实际0操作应用同一既有tools_for，再核仅兼容说明不同，不用假物理状态、不新动作。零模型积分。

I00-P14 419d737共享主候选15实际Git模块逐SHA（session用patched标识）独立overlay真导入/help/setup/C26真回执9负控；原本机非rua_r05m依赖，零模型物理，不代完整共享环境/新自主运行，不混H05。

I01-P59 科学家67b8997a补原55wire/response/22npz/preflight，双原RGB逐像素/step-time/原call代码绑定，提取固定point真实MetricView重算30查询并独立child程序，两版元数据差异仅说明，不证明语义点身份/抓取收益。零模型物理。

I01-E25 固定bfac10b S023终态173件subset/原manifest安全解包及成员SHA核；原job/memory额外附档分列，零模型物理，不重复原试次。

I01-P60 P59原55前缀截至preflight不含后继intent，StopIteration失败保留；P60从已核E25同ledger身份终态取55实际意图绑定，原55wire/response22RGBD不改，不重跑模型/物理。

I01-P61 固定bfac10b S023原终态E25按任务派发identity分物理窗、XML掌接触、156/157原回执、89已真实delivery及选定投影、158成本/185步4625扫描独核；不代全87原wire/接触对象语义/投影因果，零模型积分。

I01-P62 P61把末答前3个历史正常执行数误当含最终保护操作总派发而失败保留；P62按原终态蓝任务4派发（含最终中断）完整核，不漏末样本、不改原分母/评分，零模型物理。

I01-P63 P60只读Git懒下载已确认自有cgroup后中止（operator-stop优先原trap0不作通过），相同固定blob已取得，新ID原RGBD只读复算，不重发任何模型/动作。
I01-P64 P62原157receipt保留全部字段但另加附属保护说明，整dict相等失败；P64逐原字段值相同且保留额外字段范围，不擅删收到内容，零模型积分。

I01-P65 P63独立重算与对方JSON不全等，保留失败，P65逐差异路径原值报告/程序输出独核，不任意放宽几何容差或宣逐字段同。零模型物理。
I01-P66 P64误要求历史投影包含当前最后中断回执（实际另直接送达），失败保留；P66将历史已完成摘要与当前直接回执分开，原可见未混旧目标，零模型物理。

M02-P16 A14方向语义反例后，既有body_geometry只补已知模型opt.gravity/推导up来源，两个既有原初姿实际native初始化/只读不改状态与参数拒绝，零模型/任务动作，不当新自主收益/真实硬件标定。

M03-P14 P60真实operator-stop被旧EXIT trap记0的局部修复回归，独立CPU合成作业正常/错误/显式TERM三终态，无自动超时/模型动作。
M03-JOB27A P14子作业正常exit0，零模型物理。
M03-JOB27B P14子作业可控exit7，零模型物理。
M03-JOB27C P14子作业真实独立systemd已就绪后显式SIGTERM退出143，零模型物理/不影响他人。

I00-P15 固定419d737共享15模块实际native两原初姿初始化，Self/守护/同步双图/按需历史像素与拒跨run/禁控制只读检查；实际导入本地非overlay源码和3配置逐共同Git blob核同，零模型/任务动作，不只help也不冒称自主迁移。

I00-P16 P15原生查询完成但全源码比对发现共享r04a_arguments未含本机after_operation叶schema别名detach修，失败保留不代全共享通过。P16只读import闭包核实际差异并临时overlay固定共同源，不回退任何源分支，零物理模型。

I00-P17 在P16隔离固定共享r04a_arguments后重做真实native查询/图像/历史/全部导入源码来源核，原P15混合差异失败保留，无模型/任务动作，不回退本机修。

I00-P18 固定共享419d737未带本机f90cb34叶schema别名修复，真实工具tools_for逐字段比+最小共享整数叶反例，只多错描述不改数值约束，原输入不变；不归历史决策致因，不重复造修复，零模型物理。

I01-E26 固定0feb480 S024终态原subset/manifest逐成员核及安全解包，额外job/memory附档分列，不重跑物理/模型。

I01-P67 固定0feb480原S024终态E26独核两次无支撑双指提离/有向位移、蓝块下放21/19首碰6/19/末unknown与56实收、59原响应成本/零workspace，分第一任务效果与未完成第二放置，不改保护/原成绩，零新模型物理。

I01-P68 对S024/D138原终态E26独立八角点(含geom本地变换)投影/真实接触前后、55原历史双图214步vs当前body226步/合法observe/原p13高位平移范围核，离线特权不供Agent，不推新图足够或载荷许可，零模型积分。

I01-P69 P68原XML绝对mesh路径是科学家环境本机不存在，编译失败保留；P69不伪造mesh/改原XML，仅读原已绑定实际碰撞74/93显式box/size/pos/quat做8角投影，不加载完整模型、不新增积分。

I01-E27 固定f638c5f D140–141两原请求/响应及传感帧包安全获取，逐文件SHA清单，原S024不重跑、不执行对方核查代码，零模型积分。

I01-P70 固定f638c5f原D140/141六原件与S02455输入逐字节/像素/响应/成本及混杂项独立核，225原NPZ缺件明确保留，不据两次改选推因果/任务恢复，零模型积分。

M02-P17 S024载荷预览范围反例后，对既有OpenArm check_motion只增事实collision_scope，不改规划/控制/许可/工具/schema；两原初姿零位移查询逐原回执一致和状态不变，四登记/支撑组合仅合成语义，不据登记认持物，零模型/任务动作。

I01-E28 固定417bab1原D143225帧/PNG/标定包逐SHA/数组及D141原输入像素核；sam3_probe既有要求seed而科学家prepare缺失，登记复用原SAM03的101种子，其他两阈值/四查询不变，零前向/积分。后继M01-SAM11单批四次分割独立托管另登记，保留全部候选。

I01-E29 E28准备脚本括号错误在导入前真实exit1/零获取/零前向保留，修正并AST检查后新ID按原固定输入执行，不改科学家源/实验因素。

M01-SAM11 固定D143真实225步双RGBD单批2相机×2描述离线SAM3，原.5/.5阈值、FP32/eager与已有3.44GB权重，seed101显式补准备器缺字段。GPU2旧锁独占本任务、不动其他任务，远端独立tmux，严格新目录/不覆盖/不自动重试/全候选与空结果保留。无LLM/积分/动作/训练，不当自主收益或载荷许可。
M01-START11 原E29原件通过后，只传固定小输入/旧probe并在学校独立启动M01-SAM11；记录原源/文件SHA/执行端/日志/PID，无权重下载、原未知不重发，终态另核。

M01-ENDSAM11 仅M01-SAM11真实exit0/complete4后，逐远端/本地SHA安全收原四请求/所有mask/元数据/进展/环境/退出与GPU记录；不启动模型/积分，不删除原档，不按得分挑选候选。

M01-P20 M01-SAM11实际4前向终态后，复用MetricView/Scene Engine逐所有候选有效深度/可见几何，独立六不等式假设平移包围区间/派生覆盖图，不选最高分、不融合相机、不引用Oracle/不当载荷许可；零新前向/积分，原未知不续。

M01-P21 P20实际原mask暴露黄区杂点与蓝块可见侧面不全，沿原MetricView.inliers同时保留未经滤和既有滤后两种条件区间，不调阈值/选掩膜/改原P20。仅同原结果离线重算，零前向/积分，验证可见表面不能作为完整载荷净空。

M05-P18 东哥再次明确框架优先后，新R05F01单蓝块开发场景，仅移去旧R05N01无关第二松散物，原任务/系统/全部工具/控制/保护/预算不变。原生初始化/双图及原执行参数/静态几何逐原模型核，零语言/任务动作；不当可达或自主成功，不修改旧分母。后继是否运行唯一M05-A15须先核真实场景/部署/独立托管，不自动续批。

I01-E30 固定3f43abd S026新简单场景原subset/manifest逐成员SHA与安全解包，核接近首碰/未知和后继机会；不重复原实验、不执行对方诊断、不放宽接触，零模型积分。

I01-P71 固定3f43abd原S026 E30全10wire/response/首碰29,5/目标仍桌支撑/unknown实际送达/975扫描/后继蓝无派发独核，零模型积分，不执行科学家代码/不把上表面接触当安全误拒或认知负例。

I01-P72 固定f81dc4a独立读取SensorSession实际方法/read_live/message，外层Session显式stub，原已核S024225像素/隔离历史可读/重复及错step负控，不称S02635已提供或共同端到端；源/原包不改，0模型积分。

M05-START15 仅为新R05F01单目标一次A15准备，复用旧S27/SAM10已验部署结构但新S28/SAM12/新独立目录、当前固定源码、GPU0/2原锁，独立tmux，不恢复旧服务或动别人进程。零请求，后继真实ready/身份/资源/独立收尾核后才可A15，不自动续批。
M03-S28 新普通原4B服务，GPU0/19040。
M01-SAM12 新原SAM3服务，GPU2/19042。

M05-START16 START15缺本机工作树r04_thinking依赖在任何远端创建/请求前exit1，原日志保留；仅该类缺件从旧已验部署原字节按原request SHA核并分列继承来源，非恢复旧ID/旧进程。相同登记新S28/SAM12尚未创建，START16首次实际部署，0请求。

M05-P19 START16两新服务实际ready/idle/零旧wire/部署identity/原文件SHA/PID出生身份与模式配置核，0请求。核通过后仅M05-A15一自然单目标框架试次，不自动续批，绑定服务端清单不靠自报。

M05-P19真实缺argument_feedback字段exit1，未提交模型请求；混用当前deploy/monitor worker与旧r04依赖破坏既有兼容，不能软化客户端。S28/SAM12零wire/idle/原PID出生全核后已严格释放，release-preflight.json保存。修正6个底层native文件整组固定原已验SHA，监控层沿当前固定代码，后继新服务需新ID预检，不复活旧ID。

M05-START17 P19兼容拒绝/原两服务严格回收后，新S29/SAM13、原6底层worker整组SHA固定继承/当前监控包、原GPU0/2独立tmux与锁，0模型请求；不复活S28/SAM12。
M03-S29 新原4B完整既有参数反馈worker，GPU0/19040，M05-A15准备唯一服务。
M01-SAM13 新既有SAM3 GPU2/19042，M05-A15准备唯一服务。
M05-P20 新S29/SAM13实际ready/idle/零wire/文件SHA/PIDbirth/参数反馈与普通模式核，不取消必需字段，0请求。

M05-A15 一次R05F01-hold基础框架完整自主任务，固定协议protocol/M05-A15.md；需P20真实通过、冻结工作树、新独立systemd和原档收尾，当前仅登记不算启动。模型任务/全工具原样，无指定顺序/次数/预算/预设成功。

M05-P21 P20对尚未监听服务过早核验遭ConnectionRefused并exit1，0请求/不重启服务；现原进程完成ready.json，沿同实际S29/SAM13核原身份/idle/零wire/文件，新的只读预检ID，不将观察超时当终态。

M05-POST15 A15独立终态后完整原档/学校二副本/原模型与SAM逐回执对账，normal stop且idle/PIDbirth同才回收S29/SAM13/SSH19–20；unknown保留仅诊断不重发，0新模型/动作。
M03-SSH19 独立systemd本地19147到学校19040转发，仅自有S29。
M03-SSH20 独立systemd本地19148到学校19042转发，仅自有SAM13。

M05-P22 A15真实execute_grasp_attempt在1.5s触旧Fixture对block1的颜色回调异常，冻结原38231d5不改/不重试。候选SimpleFramework仅改sim_class为该Fixture直接父Live，去旧任务颜色回调不改物理积分/控制/保护；新原生单目标独立hold至1.55s，明确开发者保持积分非自主动作/抓取成功。

M05-P23 P22只跨旧1.5秒起点，原同callback4秒恢复也访问block1；同候选独立新实例开发者保持至4.05s覆盖两边界，不重复模型/抓取，不改旧结果，原Live积分/控制/保护，零Agent动作/语言。

M05-AUDIT15 独立托管等待真实A15 unit终态和原events，复制原physics/contacts/config/layout/operations/stages和数值轮响应到临时档运行原evaluate，不写原件；只看实际blue对象字段，不套红物体wrapper，分原部分执行/回执/终答/后被动采样。无新模型/积分/动作，不追通过，原候选和冻结树分开。

M05-P24 A15真实终态后按原100Hz physics/contacts与events.sim_s分离终答前双指无桌支撑>50mm保持/事后1.2s被动采样；原evaluate严格指标不变，核自有服务释放，不改原评分/数据，零模型积分。

M05-A16-PREP 在原单目标已完成A15后，准备同一简单世界搬放意图；SimpleRelocate只改自然任务和case标签，原全部工具/无旧色变Live/控制保护不变，模型自主位置/参数/顺序；protocol/M05-A16-PREP.md预列评价与启动条件，当前零服务/请求/积分，不算自动续批或已成功。

M05-START18 A16原R05独立简单任务登记，旧A15已收尾，新S30/SAM14、原GPU0/2锁/独立tmux、原worker完整哈希组/当前监控层，不动别人任务，0请求。
M03-S30 A16新普通原4B GPU0/19040。
M01-SAM14 A16新原SAM3 GPU2/19042。
M05-P25 新S30/SAM14实际ready/idle/零wire/PIDbirth/原模式/必需字段与文件SHA核，0任务请求；仅真实就绪后运行，不把loading误判终止/重启。
M05-A16 一次新R05F01-relocate单目标搬放框架验证，源/服务预检通过后固定独立工作树/持久unit，Agent自己选目标位置/工具/参数/停止，无任务动作脚本、控制保护不变，无自动重试。

M05-POST16 A16实际终态后原件学校第二副本/原模型SAM对账/idle/birth严格自有回收，不以stop成功同任务成功，不触原未知。
M05-AUDIT16 等原A16实际终态复制物理原件跑原evaluate/perblue结果与数字分列，使用实际冻结树Git而非复用A15版本字串，不写原件/不生成/积分。
M03-SSH21 本地19149学校19040独立转发，A16自有S30。
M03-SSH22 本地19150学校19042独立转发，A16自有SAM14。

M05-INTENT16 独立托管等原A16终态，实际blue位移/提离、终答前桌支撑无指接触尾段、release实际阶段与末FK撤离向量/幅度、被动采样分列；无指定zone不套15mm/不发明新距离阈值，不写task_success/奖励/监督，原evaluate严格指标另存，零生成积分。

I01-P73 固定3295ca3模板排序候选独核：6排列/8独立变化负控与原wire不改；明确helper仅名字绑定、caller二次全模板相等不可删，S0279原事件无preflight/delivery/dispatch。0服务调用/模型/积分，不将重建wire当原S027、不代实际usage验收。A16冻结原9826787继续不动。

M04-P05 A16原25轮check_motion/同原6fe548...body归档18关节与原cfg离线compiled原Planner.ik复算，FK精确核同，原求解参数不变；恒等查询正控/6个对称20mm开发者IK探针，只计算无碰撞/载荷/路径授权。0模型/物理积分/派发，原试次不动/不向Agent送答案/不称全局不可达。

M05-P26 Scientist H09 aa9d0a46反例后修：旧实际MRO ViewBody→Event→Live，不是简单Fixture替换；SimpleBody继承完整ViewBody只_integrate显式委托Live绕Event颜色callback。4.05s新原生开发者保持覆盖两边界、preview真实原方法身份/fit_wrist两合法值进原stale gate/临时cfg恢复，零模型Agent动作；不热修原A16/不称有效腕视角预览或抓取收益。

M05-P27 A16原已完成0–33response前缀只读核check_motion完整参数/同样例next wire真实回执/精确重复与不同snapshot/frame/rotation分组；不改变Agent能力/预算，不推内部思考/唯一因果/认知负监督，不当整轮结果，零模型积分。

I01-E31 固定a844e145 S028终态原subset/manifest安全获取/逐成员SHA，不重复物理/模型，不把对方派生摘要当独立结果；随后优先实际usage/双plan_image误拒/末撤手接触与unknown/部分运动分列。

I01-P74 固定a844e145 S028原E31全70wire/response及a11/control/ledger独立分两任务提离/位移/桌支撑尾/撤手4步3子步接触和unknown实收/42及67双读实际拒绝，成本及7600扫描核，零模型积分，不重跑或复制对方checker。

I01-P75 P74错误假定67轮拒绝同42字串，原下一wire实为unavailable or invalid reference，初核失败保留；P75核原各status与完整不同原因，不依对方摘要写一致，0模型积分，原样例不改。

I01-P76 D147/D148后继实际usage独核：原S028 E31全部70preflight expected/原wire/response服务prompt/completion/总量/原cap逐核，0服务/模型/积分，不代通用tokenization正确性或自主收益，不改预算。

M05-P28 H10后继实际原生当前快照d415合法面preview(fit_wrist=False/True)两原函数完整返回与状态/cfg不变，零动作语言；若原几何/规划拒绝留原原因不放宽，不冒实际取景/执行收益，不动原A16。

M05-P29 修正P28核查脚本将inspect_scene焦点关联误当候选列表的问题，读取原sim.views实际候选，不更改场景/选择规则/保护；真实当前快照fit_wrist两值预览、动态状态不变，原生拒绝先留audit再失败，0模型/任务动作。不覆盖P28失败，不热改A16。

I01-P77 固定a844e145两纯读parse_calls候选/原协议函数AST独立抽取，以明确Base代替上游Session额外fallback，原S02842/67响应参数、缺快照/隔离/混运动/坏身份独立正负控。0模型积分，无actor或整链采纳结论，不替换原拒绝原因/成绩。

I01-E32 固定c5b041fd D151原subset只读获取，显式R05D151-subset.tar.xz/R05D151.sha256/run_relative单run根SHA核；不执行Scientist核查器/物理/模型，不重复S028下载，后继比原控制trace。
I01-E33 固定c5b041fd D152原subset只读获取，同显式文件/单run根manifest模式，0模型物理，缺件如实记，不当自主恢复。

I01-E34 E32错误假定archive只含原run根，实际另附job日志，初核失败保留；固定c5b041fd同D151原包只读后继，以唯一32hex run根对应manifest，其余固定Git附档明确分列，不放宽原文件SHA/安全解包，不重跑物理。

I01-P78 固定c5b041fd原D151/152与S028控制ledger/a11/trace独核：原18命令/300步字节前缀、D151全trace原manifestSHA、63轮原提案非执行、D152两段17+10/接触与终态分列。零新模型物理，不把开发者路径算自主恢复/通用策略，不改原成绩。

M04-IK01 A16原25/96轮实际query/绑定encoderFK，只读比较现有SciPy dogbox/trf方法；原残差/seed/关节范围/90nfev/gtol/1e-4判据不变，identity正控/100m不可达负控。记录成功与失败，不搜参追阳性；无碰撞/载荷/运动执行许可，无新模型积分，不热改A16或给Agent答案。依据官方least_squares源码/文档，候选不代正式采纳。

M04-FB01 H11局部查询反馈：原check_motion ValueError过去绕过H08规划范围说明，候选保留原error而附原planner范围/局部求解阶段/全局可行性未知；原生identity/100m IK真实失败/错误snapshot与原EvidenceView+outer error逐字段一致，time/qpos/qvel/ctrl/ops/锁/载荷/许可同。0模型任务动作，不热改A16/不放宽规划或保护，不把描述澄清当能力收益。

M04-FB02 FB01独核器误以为只读check_motion必拒wrong snapshot，原实现实际基于当前编码器读计算，原/候选同返回可行，未授予执行许可；FB01失败保留，不增加新准入门槛。修正独核预期保持原语义，100m仍真实ik_unreachable、原error/全局未知/状态同，另合成三写入ValueError必须继续外抛。不改规划/保护/原A16，0模型任务动作。

M04-FB03 H11查询未派发，不因新捕获query error重复附整份关节/执行守护状态；保留原error与有run/time/op来源的规划范围/失败阶段，显式执行权限null。FB02原验证保留，新版本重验原生正负/字段与state不变/写异常外抛，0模型任务动作，不设Token/轮次/时间限。

I01-S029RAW1 固定67e2a1aa原S029 subset/完整manifest只读获取与成员SHA核，无Scientist checker/模型/物理；独立核分时搬放、后续重抓unknown、实际plan_image/隔离历史图送达，旧分母不改、不重复试验。

I01-S029CHECK1 原67e2a1aa S029161成员SHA后独核77wire/usage/delivery、146/307/421时点物理与末511释放unknown分列、46动作图47实收/后继、64双读与65取510图66实际双图；原510 NPZ未在subset，不冒像素源相等，明确最小缺件请求。0模型积分/新执行，不改原分母/保护，不把重复操作唯一归因模型。

I01-S029CTX1 原S02943.wire与23/41/43实际响应只读比较：同active goal身份、已开指/撤手307步历史边界仍在、41自述不逐字保留的竞争解释，0生成积分，不唯一归因压缩或模型，不注入真值/固定停止流程。

I00-H0508CHECK1 固定共同b8c1e976七原文件SHA隔离overlay，原semantic_view_test用本机既有原fixture执行，服务transport原合成、socket/mj_step陷阱禁止，未选依赖显式Monitor树，非共同全闭包/真实SAM/物理/自主收益。只解除缺fixture不可跑的有限回归，不重复实际模型或积分。

M05-LOCAL16 A16真实delivery_unknown终态后本地完整原件tar/逐成员SHA/源前后无改，独立托管，远端SSH超时不假装二副本完成；原末request不重发/服务不按旧ID回收，不新模型或积分，大包本地留存仅小manifest/audit上Git。

I00-SOURCECACHE1 原H0508CHECK1真实活跃卡Git lazy fetch且TLS失败，固定b8c1e976七小源经GitHub contents取回并与commit ls-tree Gitblob身份/SHA逐核后写cache对象，不改分支/refs/worktree，不重复模型物理或重启原job；仅来源补齐，不当测试通过。

I00-H0508CHECK2 勘误：SOURCECACHE1补齐七原blob后，原CHECK1在停止前已自行exit0并完成6测试，stop命令实际未找到unit，没有143或中断。复核脚本前置assert失败后shell仍续行，导致多开一次同样的6项纯CPU合成服务测试，CHECK2也0；这是重复验证，不计12独立案例。GIT_NO_LAZY_FETCH仅父命令设置未传systemd子环境，不能称已禁隐式网络；实际原blob均已缓存，无新模型/积分。保留两个真实exit/log/来源，不因重复验证扩大验收范围。

I00-CLI01 固定共同09d052f实际CLI源经Gitblob/SHA核，实际select/main+显式runpy后端stub独核十路由/原八映射/参数不改/两新后端异常传播sys.argv恢复/缺选择负控。零后端导入/模型/物理，不代实际--help或统一API/跨本体策略；当前无服务器依赖。

I01-D156157CHECK1 固定D156真实两个方法AST+显式Base/Future隔离读正负控，D157实际delivered函数对S029原5文件与独立负控副本，原文件不变；探测accepted_response确认边界，不把raw/unverified当学习，0模型/积分/新线程，不代共同全MRO或D097原结果复现。

I01-S029FRAME510 固定28b24f9b唯一补件原NPZ2068718字节/c5b241...原SHA，独立解码与既有66.wire两RGB数组逐像素核，step/run/time/回执/原来源绑定；深度K/T仅盘点不冒标定验证。25.5历史不等25.55终态/停稳，0生成积分，不重跑原试次/不改unknown。

M02-NATIVEEXP01 原A15首0/1交换+BoundService原journal，OpenArm native原经历适配现有Memory形状；复用已校验身份/完成进度/响应fingerprint与原events/nextwire同。共享固定Memory.record/query真实新journal回环/unknown条件保留，六独立副本错身份/缺接受/错摘要/重复/next未知/错反馈负控，0模型积分，不默认在线/不读评价真值/不升监督或跨本体策略收益，不动原试次/Scientist分支。

I01-D158CHECK1 固定2dc341d5实际Session.model_tools/actor AST与原Assets/Memory/access/prompt函数，显式Base拒绝stub/独立历史fixture，核隔离只读/同名双来源/条件unknown/原store无变/缺Memory/坏身份/写与身体路由回原基类/提示不宣传recall。非完整MRO或S029隔离实放/新模型物理，不代基类保护认证或恢复收益。

I01-D159CHECK1 固定e07cb11f实际delivered函数/原S029五文件正控，两轮分别false/非布尔/缺/错wire/同区间重复/迟到十二负控与不相关其他wire正控，原件SHA不变，不重跑模型物理，不改D157原反例或历史成绩，不把accepted当物理/学习真值。

M02-NATIVEEXP02 增量采纳Scientist共同dde8f8d6原native adapter（固定Gitblob校验），两轮submitted wire+client_request_id指纹与BoundService原post匹配；原A15真实两journal正控/既有六负控+两轮替换消息负控，共八项/现有Memory真实回环，0模型积分。不冒worker渲染/完整提示词语义或恶意日志认证，原EXP01边界与记录保留/不追写，H12共同采纳仍独立记。

M05-REC16 东哥告知服务器恢复，先真实核S30/SAM14原PID/birth/ready/idle匹配，原末5eff...服务completed194输出/73927Token但client未知不重发。独立托管原118wire/回复/进度/token全对账及服务原档本地复制，原件无变，0新模型积分；不恢复原Agent/不派发迟到选择。二副本及严格自有释放后继分开。

M05-REC17 REC16源归档器缺本地rsync目标父目录而失败，原退出/日志保留，无模型重发/物理；仅建新独立目标目录修，仍按原S30/SAM14出生身份/idle与118原件对账，不改A16原记录或未知交付。

M05-END16 依赖原REC17真实成功audit，核原315清单同POST16原SHA后学校完整二副本/全目录逐SHA回读；再复用POST16固定release.py及services.json原SHA，保PID birth/ready/idle/全118身份终态，唯一变更回收记录文件名release-REC17。仅自有原S30/SAM14严格释放，不动他人，不重启forward/Agent/模型，不改变客户端unknown或迟到派发，0新模型积分。失败保留已完成步骤不盲重跑。

I01-D160161CHECK1 本机 isolated_job.py -m rua_r05m.review_handoff，R05M-sources/I01-D160161 固定22d0dd78及a4f6636c，对原S029RAW1重建交接、实测纯handoff及负控，逐请求核预算/图片/回执/成本/缓存，不生成不积分不派发；输出同名作业audit.json。

I01-D160161CHECK2 同CHECK1。原验算器误设所有assistant有tool_calls，实际59是旧终答无工具且索引calls=[]，保留失败；仅按assistant角色与实际空数组核。

M04-IK02 isolated_job.py 本机 -m rua_r05m.seed_audit 原A16 run目录；全96实收check_motion按原测量重构，同原Planner/边界/阈值，对拒绝项仅比较关节范围中点和此前各不同实测快照种子，首解保留FK复差及最大关节差；不查未来、不作路径/载荷许可，不调用模型不积分不派发。记录同名作业audit.json，未解不推全局不可达。

M04-FB04 本地 isolated_job.py -m rua_r05m.feedback_wires A16原目录，逐对检查原下一请求实际送入的工具消息/转换工具可见性/名义与实测位移，含117服务收到但终答未交付单列。无新生成/积分/派发，audit.json。

M04-FB05 本地 isolated_job.py -m rua_r05m.refusal_geometry_check A16原目录，六快照内原91 IK拒绝，原生只读查询与记录四元数独立换算对比，旧ID、合成碰撞/未分类负控，零积分/派发/生成，audit.json。H13仅候选。
M04-FB06 本地 isolated_job.py -m rua_r05m.query_failure_native，复用FB03原生只读回归，标准初始化后无动作，不启动服务或生成；同名audit.json。

M04-FB07 同FB05。首核查器漏建Review.call只读依赖cameras_by_id，失败保留；仅补空目录，不模拟观测或改求解。

I01-S3031A 本机 isolated_job.py -m rua_r05m.placement_review，I01-S3031下固定d96fe33b/a9e0ac52/f8418a66原件及原S029，逐SHA/交接/物理窗/指触与无承托持续复算。0新生成/积分/派发。audit.json。

I01-MEM165A 本机 isolated_job.py -m rua_r05m.memory_pair_review 核I01-D165固定068fe4cb/c223ed8f原包、S022/023原账本与八点来源；只读不执行输出，零生成/派发/积分。audit.json。

M04-PV01 本地 isolated_job.py -m rua_r05m.preview_state_check 原SimpleFramework标准初始化，只读真实预览有效/错误索引及已有高度对照，核grasp_height有无与数值。无新模型或任务动作，audit.json。

M04-PV02 同PV01原生只读四条件，H14仅精确恢复grasp_height字段存在性，原操作/几何/求解规则不动。

M04-TR01 本机 isolated_job.py -m rua_r05m.transport_scope_check 原A16目录，原关节/FK/观测高度与routes只读复算，碰撞阶段陷阱。真实dispatch/perform方法仅以合成place异常测反馈和同文本负控，零任务动作/积分/生成。输出audit.json。

M04-TR02 本机 isolated_job.py -m rua_r05m.transport_wire_check，SimpleRelocate原生初始化、实际snapshot及外层调用，place方法以A16同类合成异常与真实无载荷拒绝交替，防串号，不触发任何运动/新模型。输出audit.json。

2026-12-24 北京时间，东哥恢复R05服务器研发。单独一次新实例，不续跑或重发A16。Agent独立选择桌面位置、行为、取证与停止。原单蓝块简单布局、原用户目标、与A16相同的部署及保护，接H10/11/13/14/15，因此非单变量对照。按提离、搬运、稳定桌面释放、撤手、终答分项判读，区分名义/反馈送达/实际物体效果，不要求触发拒绝或调用SAM，无学习标签，无时间轮次硬限制。
M05-START19 本机isolated_job.py -m rua_r05m.simple_service_start M03-S31 M01-SAM15。学校既有普通4B和SAM3，原M03独立桥、真实进度、取消、严格身份，tmux -L rua05m及GPU锁。日志学校experiments-lite/R05M-<id>，本地R05M-jobs/<id>。
M03-S31 GPU0 19040独立4B，仅A17。
M01-SAM15 GPU2 19042独立SAM3，仅A17。
M03-SSH23 systemd用户evorua-R05M-SSH23 19151转19040。
M03-SSH24 systemd用户evorua-R05M-SSH24 19152转19042。
M05-P30 本机isolated_job.py -m rua_r05m.simple_service_preflight M03-S31 M01-SAM15 实核ready/身份、监控源码与原部署比对、零在途，预检后再发。
M05-A17 独立冻结~/evorua-r05-a17，本机isolated_job.py -m rua_r05m.simple_framework R05M-M05-A17 --task relocate --vlm-port 19151 --semantic-port 19152 --deployment-file <M05-P30>/deployment.json --request-journal <M05-A17>/requests。单写，仅新ID一次，未知停不重发，完整保留原结果。
M05-AUDIT17 本机isolated_job.py -m rua_r05m.simple_terminal_audit <A17真实run> evorua-R05M-M05-A17 等实际终态后只读核成本与物理。
M05-POST17 复用POST16固定脚本及回执复核，替换本次身份路径，独立systemd单写，出终态归档学校二副本逐SHA，正常终态且服务身份、全回执及idle核同才回收自有S31/SAM15与SSH23/24。异常保留，不重发。

I01-D168169A 本机 isolated_job.py -m rua_r05m.wait_and_repair_review 固定bb108557/d9612654，复用P19和E06原包12条、E01原包S001与独立inventory，实际等待/物体及两对修订后真实回执复算。无生成、积分或模型程序执行，audit.json。

I01-RB98A 本机 isolated_job.py -m rua_r05m.rb98_export 只读比对R04原52与16G0迟到服务对，补独核缺件pair.tar.xz、audit.json。无生成/重放/积分。

I01-RB98B 同A只读，A误将模型请求别名与返回的全名比较，依据原open_worker.py:24–25校正，增加原revision校验，保留A退出1。

I01-RB95A 本机 isolated_job.py -m rua_r05m.rb95_mirror 原RB88索引689件逐SHA比对本地和学校PWR01原档流，单列四后补评估、124外置。只读零推理积分，cross.tsv、audit.json。

I01-RB95B 同A只读双端比对。A退出1因后补四件不在执行目录。改从实际reconcile目录读该四件，保留原685项与两端独立SHA。

M05-P31 本机 isolated_job.py -m rua_r05m.a17_timing 30 只读已落盘9–30回复与10–31下一输入，核A17规划拒因、合法修订、图像字节/像素与时间，非终态不干预。

M05-INTENT17 本机 isolated_job.py -m rua_r05m.relocation_evidence /home/yjd/evorua-r05-a17/simulation/runs/c51614bb3fd84045bcf5a0f5c7ff15b4 依原unit终态，只读分列双指承载与原搬放效果、排除被动末段，无推理积分。

M05-END17 本机 isolated_job.py -m rua_r05m.finish_a17 POST17 非正常终止保留后一次性核325异机原件、43服务配对、42完成及唯末OOM、原worker已退出、idle与birth、严格回收自有两桥/SAM及转发。无重放。
M05-P32 本机 isolated_job.py -m rua_r05m.a17_timing all 终态全部9–41轮后继原输入，复用P31核图像及真实时间。

M04-B01A 本机 isolated_job.py -m rua_r05m.b01 开发者新实例重建已知抓取，校验原关节FK及载荷绑定后只读两原落点高度/姿态/偏航及携载扫掠。非自主，不写原档。
M03-B03A 本机 isolated_job.py -m rua_r05m.b03 原41/42请求输入、服务、显存和终态比对。

M03-B03B 本机 isolated_job.py -m rua_r05m.b03_launch，学校tmux rua05m独立 M03-S32 GPU1:19041 原S31实现和 M03-S33 GPU3:19043 既有delta_sequence 512。各按原41、42完整输入顺序、每项最多一次新ID，无工具派发，异常止本臂，无时间/Token截断。原guard跟踪与逐身份释放，原请求状态不变。

M04-B01B 本机 isolated_job.py -m rua_r05m.b01_range 复用A17精确重建状态，仅静态原规划、腕点上界与邻域开发者控制，不派发。

M04-B01C 本机 isolated_job.py -m rua_r05m.b01_bound 仅编译模型静态关节轴上界核对，32构型不变量及两点全部高度姿态对照。

M04-B01D 本机 isolated_job.py -m rua_r05m.b01_validate 新开发者单物体见证，绝不提供给自主Agent。过期、两原点、开发者近点只读检查不改变状态。原派发首拒后刷新并以开发者近点检查实际搬放，保护不改。

M03-B03C 本机 isolated_job.py -m rua_r05m.b03_review 等S32/S33真实exit，归档原件，复核完整输入、服务、生成ID与显存及回收。

M03-B03D 同C原档只读审计。C错误读取events内增量ID，真实ID按tokens.jsonl逐段复算，保留C错误。
M04-B01E 本机 isolated_job.py -m rua_r05m.b01_score runs/549583298c2c450e882e9bb61ca6456d 开发者见证接触、物体轨迹、释放与撤离对账。

M05-START20 本机 isolated_job.py -m rua_r05m.simple_service_start M03-S34 M01-SAM16 delta512 学校tmux独立单写，S34 GPU0已测分块、SAM16 GPU2原服务。M03-S34 M01-SAM16 仅A18，不自动续批。
M05-P33 本机 isolated_job.py -m rua_r05m.simple_service_preflight M03-S34 M01-SAM16 检查启动身份、源码、idle与零请求。
M05-A18 本机独立冻结树 isolated_job.py -m rua_r05m.b01_autonomous R05M-M05-A18 --vlm-port 19153 --semantic-port 19154 --deployment-file ~/evorua-sim-runtime/R05M-jobs/M05-P33/deployment.json --request-journal ~/evorua-sim-runtime/R05M-jobs/M05-A18/requests。原A17任务和简单布局，新增可选只读check_placement和几何解释。无答案/顺序/调用限额，监测控制、拒绝、实际搬放支撑撤离、自主停止、终态。B03已验证分块候选，仅此隔离试次，不作单因素推断。
M05-POST18 原POST17脚本固定哈希换身份，异机副本/服务回执/正常终态及idle出生身份核后仅释放自有资源。
M05-AUDIT18 本机 simple_terminal_audit 实际终态副本核。M05-EFFECT18 本机 b01_score 原轨迹排除被动样本，独立触发。

M04-B01F 本机 isolated_job.py -m rua_r05m.b01_archive 逐原样本比对两开发者前缀与A17，原档两份落学校 experiments-lite/M04-B01F-B01 逐SHA，精简物理包供独核。

M04-B01G 本机 isolated_job.py -m rua_r05m.b01_contact 只读 A18 已送达11/15输入与原快照关节，A17重建载荷作同状态对照，原轨迹首碰对与扩展偏航静态核对，不改在途。
I01-B04A Monitor local isolated_job -m rua_r05m.b04_review 84e027eb B04 original SHA/pixel/physics audit only; job directory outputs.
M04-B01H Monitor local isolated_job -m rua_r05m.b01_pair_check, A18 two scratch negatives and B01E positive, gated predicted pair diagnostic vs B01G; no dynamics.

M05-EFFECT18 Monitor local isolated_job -m rua_r05m.b01_score /home/yjd/evorua-r05-a18/simulation/runs/d46bcd5e92ad4968915df00e522ba546 read-only, job dir. Earlier launcher rejected compound ID before start.

I01-B02A Monitor local isolated_job -m rua_r05m.b02_verify fixed c9dfe5d7 A17 43 inputs, 54 readbacks, B183 and B05. No model or simulation. Job dir.

I01-B02B Monitor local isolated_job -m rua_r05m.b02_verify original snapshot fetch for terminated A17. A wrapper correctly refused non-stop. No model or physics.

M02-R06P01 R06 Monitor local isolated_job -m rua_r06m.verify developer single isolated grasp prefix; compare A17/A18 original stops, absolute vs relative clear, stale and no integration during probes. R05M-jobs/M02-R06P01, no server.

R06 E01 OpenArm single blue object A18 task, one unscripted simulation on fixed detached worktree ~/evorua-r06-e01. No cap on inference duration or number of calls, stop under native termination/error protections. Score task effects per b01_score, separate new choices from scripted controls and historical outcomes.
M05-R06START1 Monitor isolated_job -m rua_r05m.simple_service_start M03-S35 M01-SAM17 delta512; R05M-jobs under existing runtime; tmux -L rua05m on evorua, model 4B existing GPU0, SAM3 GPU2, SSH27/28 persistent localhost 19155/19156 to 19040/19042. No prior requests.
M05-R06CHECK1 Monitor isolated_job -m rua_r05m.simple_service_preflight M03-S35 M01-SAM17, verify readiness, identities and source. No client requests.
M05-R06E01 Monitor isolated_job -m rua_r06m.autonomous R05M-M05-R06E01 --vlm-port 19155 --semantic-port 19156 --deployment-file R05M-jobs/M05-R06CHECK1/deployment.json --request-journal R05M-jobs/M05-R06E01/requests. Same semantic goal as A18, snapshot_context c9dfe5d7 and Space 5ccaddb. Agent chooses actions, observe input and effect. No unknown replay.
M05-R06POST1 POST18 adapted for new birth identities and fixed source. Verify all originals, receipts and second copy before release.
M05-R06SCORE1 Monitor isolated_job -m rua_r05m.b01_score runs/<actual E01 run> after terminal. No model or motion.

M01-R06TRACE1 Monitor laptop independent terminal receipt readback -m rua_r06m.timeline ~/evorua-r06-e01/simulation/runs/77ea525502994631803749194743acdb ~/evorua-sim-runtime/R05M-jobs/M05-R06E01, original terminal data only, no generation or dispatch.

M03-R06C01 Monitor local isolated_job -m rua_r06m.contact_contract original E01 turn 3 vs future select_contact contract and 16 combinations. No execution, services or model.

M03-R06C02 Monitor local isolated_job -m rua_r06m.contact_contract using E01 original, dynamic tools_for with previous operation and live argument validator. No dispatch or model.

M05-R06ARCH1 Monitor laptop -m rua_r05m.audit_episode original E01 77ea525502994631803749194743acdb vs POST1/vlm-server on terminal, SHA index, wire checks and private compact archive.

M01-R06TRACE2 Monitor laptop -m rua_r06m.timeline identical E01 original and job as TRACE1. Distinguish accepted notices from worker identity samples. No replay. ARCH1 unnecessary as POST1 already saved archive.

M01-R06FRAME1 Monitor laptop isolated_job -m rua_r06m.frame_receipts ~/evorua-r06-e01/simulation/runs/77ea525502994631803749194743acdb. All original snapshot metadata, joint sample differences, images vs client messages, native resolution depth and K/T. No model, replay or physical integration. Output R05M-jobs/M01-R06FRAME1.

M01-R06STREAM1 Monitor laptop isolated_job -m rua_r06m.stream_check. New developer OpenArm hold diagnostic, existing Live watch_cameras, 300 simulator hold steps, one writer, concurrent read-only packet consumption and six negative controls, R05M-jobs/M01-R06STREAM1. No Agent, server, task action or hardware.

M01-R06PAIR1 Monitor laptop isolated_job -m rua_r06m.stream_pair. Matched known B01 developer grasp on two new worlds with native Live 0.25 s dual stream. Serial consumption after return vs concurrent consumption, same controller, no model, no external service. Compare complete logged physics, contacts, RGB and delivery clocks. R05M-jobs/M01-R06PAIR1. Stop on unknown or failed first operation.

M01-R06DELTA1 Monitor laptop isolated_job -m rua_r06m.compare_packets. PAIR1 original 136 packets only, quantify failed equality by field, no replay. R05M-jobs/M01-R06DELTA1.

M01-R06PHASE1 Monitor laptop isolated_job -m rua_r06m.phase_receipts PAIR1 read-only. Count captured and ready packets inside dispatch and strictly before a later pre-close capture on local monotonic clock. Cross-check all original hashes and nearest recorded right-arm velocity. No replay, model, integration or dispatch. R05M-jobs/M01-R06PHASE1.

M01-R06INPUT1 Monitor laptop isolated_job -m rua_r06m.input_check. PAIR1 full native RGB transfer and provenance negatives, both streams. R05M-jobs/M01-R06INPUT1. Offline only, no dispatch or model.

I01-R06CAP1 Monitor laptop isolated_job -m rua_r06m.cap006 fixed 632443ba extracted parser methods. All two/three read combinations including route_options, insert six excluded tools at every position, state and duplicate checks. Synthetic only. R05M-jobs/I01-R06CAP1. No inference, physical or service work.

I01-R06CAP2 Monitor laptop isolated_job -m rua_r06m.cap006. CAP1 missing fixture defer_refresh_image, exercise both settings. Preserve first failure. No model/actor.

M01-R06REVIEW1 Monitor laptop isolated_job -m rua_r06m.review_check. PAIR1 real dual RGB packet with synthetic transport, delayed, exception, invalid tool answer and failed response, duplicate suppression. No real inference, robot, or simulator action. Output R05M-jobs/M01-R06REVIEW1.

M05-R06LIVE1 Monitor laptop isolated_job -m rua_r06m.host_review. One new B01 developer grasp with native stream, review first in-operation dual image using one existing school Qwen3.5 4B S36 delta512 GPU0 tmux rua05m port19040 via job-owned localhost19157. No SAM, control from model, resubmission or episode replay. Measure ready relative to dispatch return. R05M-jobs/M05-R06LIVE1, simulation/runs/<logged>, school experiments-lite/R05M-M03-S36. Exact receipt and PID birth before release. If failure preserve for manual reconciliation.

M05-R06LIVE2 Monitor laptop isolated_job -m rua_r06m.host_review. Fresh single developer simulation and one read-only school S37 GPU0 Qwen3.5-4B request, same timing design as LIVE1 with native PROFILE restored. No prior delivery, no replay. R05M-jobs/M05-R06LIVE2 and simulation/runs/<logged>, experiments-lite/R05M-M03-S37.

I01-R06CAP3 Monitor laptop isolated_job -m rua_r06m.cap006 /home/yjd/evorua-sim-runtime/R05M-sources/c9204c3d original c9204c3d turns 30/32/35/38 verified SHA, parser-only fixed CAP2 implementation, no model or physics. R05M-jobs/I01-R06CAP3.

M01-R06AGE1 Monitor laptop isolated_job -m rua_r06m.age. Read only LIVE2 simulation and model receipt, bracket reply with actual captures and audit sampled contact and arm change. R05M-jobs/M01-R06AGE1. No inference or physics.
I01-R06PACK12 Monitor local isolated_job -m rua_r06m.suffix_unpack. S001 909b8d5e and S002 04cd44bb read-only subset digest verification and extraction in private job dir. No remote or execution.
I01-R06TAIL12 Monitor laptop isolated_job -m rua_r06m.suffix_review. PACK12 original S001/S002 evidence, independent source and clock audit then 04cd44bb reference comparisons. Job dir JSON/log. Offline only.
I01-R06REF12 Monitor laptop isolated_job -m rua_r06m.suffix_compare. Same fixed 04cd44bb with matched offline calibration, scene, source and schema assets, no robot dispatch. Compare to published outputs after TAIL12 independent JSON.
I01-R06REF12B Monitor local isolated_job -m rua_r06m.suffix_compare. Restore R01/a0/views.json from research/mujoco/r01_a0 exact b558e854; same 04cd44bb inputs and output checks, no simulation.
I01-R06REF12C Monitor laptop isolated_job -m rua_r06m.suffix_compare. All transitive Python imports matched to 04cd44bb including deferred session_type delegate. Same PACK12 and TAIL12, reference outputs only.
I01-R06LOCAL4 Monitor laptop isolated_job -m rua_r06m.local_receipts. Apply request_lifecycle to final 97 local journals, check request/reply fingerprints and actual progress. No network or replay. Job directory JSON.
I01-R06REF12D Monitor laptop isolated_job -m rua_r06m.suffix_compare. Same inputs, restore R05S005/003 prompt texts from fixed 04cd44bb, hash matched. No simulator or server.
I01-R06LOCAL4B Monitor laptop isolated_job -m rua_r06m.local_receipts. Same client records. Omit absent response key for progress-only samples as required by check_progress. No server.
I01-R06PACK34 Monitor local isolated_job -m rua_r06m.suffix_unpack cue. Pinned 97b4f981 S003/4 SHA/archive and seven-source timing review inputs, independent offline job output.
I01-R06CUE34 Monitor laptop isolated_job -m rua_r06m.cue_audit. Offline S003/4 from PACK34, compare 2 RGB PNGs per opinion, first delivery, control clocks, physical contacts and displacement. JSON in job directory.
I01-R06CUE34B Monitor laptop isolated_job -m rua_r06m.cue_audit. Same physical subset, check exact JSON-escaped historical_opinion field including embedded line breaks.
I01-R06CUE34C Monitor laptop isolated_job -m rua_r06m.cue_audit. Same read-only package, extend to bilateral lift from reset terminal, actual post-lift Y, neighbor, support drift and withdrawal.
I01-R06HAND4 Monitor laptop isolated_job -m rua_r06m.handoff4. Offline readback and compact SHA handoff of RAW4 and 97 client journals for Scientist b981b27e. Job dir only, no server.
I01-R06HAND4B Monitor laptop isolated_job -m rua_r06m.handoff4. Same inputs. Accept indexed canonical relative subpaths for segment-7 assets, retaining path safety and hashes.
M02-R06AXIS1 Monitor laptop isolated_job -m rua_r06m.axis_review. E04 full 97 local turns; check fixed-axis geometry against measured orientation, unchanged radial output and synthetic reachable projections. No dispatch/server/production.
M04-R06AXIS2 Monitor laptop isolated_job -m rua_r06m.axis_witness. One fresh isolated developer grasp on B01 single block, no model. Compare matched radial checks, stale snapshot, base and relative previews at (.529842489,0), (.529842489,-.15), (.28,-.2), same guarded place at (.28,-.2). Not E04 replay or E05. JSON in job dir, simulation/runs by ID. M04-R06AXIS3 Monitor laptop isolated_job -m rua_r05m.b01_score runs/<AXIS2 run> original physical evidence only.
M04-R06AXIS2B Monitor laptop isolated_job -m rua_r06m.axis_witness. First developer test ended before placement on invalid numpy scalar offsets. Fresh single controlled instance, identical points via native JSON types, no agent or server. M04-R06AXIS3B Monitor laptop isolated_job -m rua_r05m.b01_score runs/<AXIS2B run> after exit.
M04-R06HOLD6 Monitor local isolated_job -m rua_r06m.hold_reconstruct. Recover E04 missing time by short constant-control MuJoCo interpolation, validate against exact 18 joints, TCP and independent next q/v; only if matched, recreate closure transform, 9 original query controls and existing 5x7 scratch probes. No live actions, no server or model. Outputs in job dir.
I01-R06PACK56 Monitor laptop isolated_job -m rua_r06m.suffix_unpack pair56. ea9a7fe5 source manifests, S005/006 original subset verification only, no server or replay.
I01-R06CONTACT56 Monitor local isolated_job -m rua_r06m.contact56. PACK56. Independent raw pad projection, event/clock/receipt error separation and S005 image, delivery, physical review. No model or physics.
I01-R06X6 Monitor laptop isolated_job -m rua_r06m.exchange_review. All six fixed ea9a7fe5 indexes vs original 3 PACK jobs. Independent linkage, hash, goal, decision, dispatch, receipt and missingness check. No learning.
I01-R06NX1 Monitor laptop isolated_job -m rua_r06m.native_index. E02–04 original local terminal exchange pairs, unique operation binding and unknown exclusion. Job JSON. No replay, training or physics.
I01-R06NX2 Monitor laptop isolated_job -m rua_r06m.native_index. Keep NX1 exit1 (terminal field misread), verify exact unknown envelope and request receipt separately plus model inventory. No generation/integration.
I01-R06PACK7 Monitor laptop isolated_job -m rua_r06m.suffix_unpack late7. 787e6e22 original S007 95 members + independent source image and side files. No model, physics or replay.
I01-R06LATE7 Monitor laptop isolated_job -m rua_r06m.late_review 7. S007 PACK7. Full-frame image hashes, direction, at-turn historical availability, paired exchanges, side and physical reconstruction. No physics/generation.
I01-R06WCH1 Monitor laptop isolated_job -m rua_r06m.watch_review 3da9f219b7ed2fe7f3771f1329e028b8e2c6fd20. Fixed sensor snippets and real actor/receipt probes. Synthetic inputs, no worker, model or physics. Exit records harness health, evidence raw outcomes.
I01-R06X7 Monitor laptop isolated_job -m rua_r06m.exchange_delta. Recompute 6d058071 seven archives vs actual event/preflight/decision and unchanged original hashes. No service or physics.
I01-R06WCH2 Monitor laptop isolated_job -m rua_r06m.watch_review 3799779b original WCH1 exact probes on Scientist correction; no model or physics.
M05-R06TWO1 Monitor laptop isolated_job -m rua_r06m.two_witness. Management f92d9b6c I03-TWO. One fresh developer-only instance, original guard, no model or SAM. Preserve first refusal, no retry.
I01-R06PACK8 Monitor laptop isolated_job -m rua_r06m.suffix_unpack 8. Pin S008 and D001 at 83ab7413. Verify 105 and 13 archive members plus late serial side evidence. No generation/physics.
M05-R06TWO2 Monitor laptop isolated_job -m rua_r06m.two_review. TWO1 terminal archive. Original 64 seeds, command-end joints and last object sample; separate approach path from endpoint blocking on scratch MuJoCo FK. No live physics or model.
I01-R06PACKD2 Monitor laptop isolated_job -m rua_r06m.suffix_unpack d2. 051519ca D002, original 13 members and source SHA only.
I01-R06HLD8 Monitor laptop isolated_job -m rua_r06m.late_hold. PACK8 S008 f834e6c2, end locked, inspect 41–44 wires/hold samples, distinguish reserve argument refusal and partial physical recontact; no replay.
I01-R06HLD8B Monitor laptop isolated_job -m rua_r06m.late_hold. Same inputs, select original run ID rather than all directories (first reader exit1). No physics/model.
I01-R06HLD8C Monitor laptop isolated_job -m rua_r06m.late_hold. Preserve B exit1, include original EXT assignment in pinned reserve namespace. No simulation or dispatch.
I01-R06WPH1 Monitor laptop isolated_job -m rua_r06m.watch_physics. PACK8 and PACKD2 with PACK7 prefix, body and clocks. Verify 13+13 actual source members incl hash binding, count, residual and full ordinary successor. Read-only.
I01-R06PACK9 Monitor laptop isolated_job -m rua_r06m.suffix_unpack 9. S009 e47a1cd5 45/71 original SHA only; no simulation.
I01-R06GRIP9 Monitor laptop isolated_job -m rua_r06m.grip_transition. S003–009 original packets, XML and contact/timing, D046 side vs fingertip geometry, first carry vs closed command. No inference or simulation.
M05-R06TWO3 Monitor laptop isolated_job -m rua_r06m.two_layout. 9ff3dcda plan. Seven static copies × 64 fixed attempts, only transform the second object with its surface. No dynamics, model or live dispatch.
M05-R06TWO4 Monitor laptop isolated_job -m rua_r06m.two_witness --separated . 19124292 plan; same two-object witness with alternate registered red location, original control, single developer run, no model.
M05-R06TWO5 Monitor laptop isolated_job -m rua_r06m.two_effect . Source TWO1 and TWO4, operation and stage identity, both objects on both windows, support and measured TCP. Read only.
I01-R06JOIN1 Monitor laptop isolated_job -m unittest -v rua_g.test_open rua_r06m.test_continuation . Prior and candidate request loop, followups, isolation, unknown, controls. No physical integration or requests.
I01-R06PACK10 Monitor laptop isolated_job -m rua_r06m.suffix_unpack 10 . Original subset R06S010 661a23ec and D003 1cfb27ea, independently verify 75+13 hashes, offline only.
I01-R06PACKD4 Monitor laptop isolated_job -m rua_r06m.suffix_unpack d4 . D004 5dabd8ae match 13 portable SHA, no control or inference.
I01-R06PACKD5 Monitor laptop isolated_job -m rua_r06m.suffix_unpack d5 . D005 f08dfe82 match 13 portable hashes, no control or inference.
I01-R06REL10 Monitor laptop isolated_job -m rua_r06m.release_sequence . S001,S002,S010,D003–5 raw packets, first off-table scan and permissions, matching physical fields, hold, release and withdrawal. No physics or inference.
I01-R06REL11 Monitor laptop isolated_job -m rua_r06m.release_sequence . REL10 S010 printed earlier boundary in log only; fix print and separate settled versus initial neighbor and two origins of retreat. No model or physics.
I01-R06JOIN2 Monitor laptop isolated_job -m rua_r06m.join_probe . TWO plan. Synthetic messages, isolated body init, two user goals and two same-time snapshots, real historical RGB reread, no action/model/server. Not autonomy or inference usage.
I01-R06JOIN3 Monitor laptop isolated_job -m unittest -v rua_g.test_open rua_r06m.test_continuation . Check stricter call identity binding and unchanged optional driver prior to common-tree test; no simulation or inference.
I01-R06PACK11 Monitor laptop isolated_job -m rua_r06m.suffix_unpack 11 . R06S011 83ddaeca plus 5761fed1 measurement correction; 75/137 file hashes only, no control or inference.
I01-R06SER11 Monitor laptop isolated_job -m rua_r06m.serial_audit 11 . S011 current task identities, responses, delivered receipts, movement windows, handoff, decline and original S010 input comparison, no inference or physics.
M04-R06PAIRCAUSE1 Monitor laptop isolated_job -m rua_r06m.pair_probe . 6cea0510. TWO1 replay static candidate seeds/scene copy with and without conditional evidence, negative controls, no integration or model.
I01-R06PACKS12 Monitor laptop isolated_job -m rua_r06m.suffix_unpack s12 61011d72 archive & original members to new R05M-jobs/I01-R06PACKS12.
I01-R06SERA12 Monitor laptop isolated_job -m rua_r06m.serial_audit 12 original exchanges, user boundary, terminal identity and measured goal windows in R05M-jobs/I01-R06SERA12. No model or integration.
I01-R06SERA12B Monitor laptop isolated_job -m rua_r06m.serial_audit 12 SERA12 stopped at sensor_history; validate dedicated sensor_request/result receipts, keep original failure. No model or physics.
I01-R06MID12 Monitor laptop isolated_job -m rua_r06m.intermediate12 per-close physical windows, actual release anchor, original 83 wire history and source hashes. No model, integration or changed scoring.
I01-R06MID12B Monitor laptop isolated_job -m rua_r06m.intermediate12 original MID12 stopped on image-only first request. Locate optional historical text by role/type, preserve source and failed audit. No physics or model.
I01-R06PAGE12 Monitor laptop isolated_job -m rua_r06m.paged_identity_review pinned 32466a05 pure projection on original S012 75.wire and 22 actual receipts plus real unknown; zero model/physics. R05M-jobs/I01-R06PAGE12.
M03-R06QUERY1 Monitor laptop isolated_job -m rua_r06m.persistent_read_check seven isolated local HTTP fixtures, original submit once, delayed GET, wrong identity, lost ack, malformed payload, dead worker, local stop. No server/model/physics. R05M-jobs/M03-R06QUERY1.
M03-R06QUERY2 Monitor laptop isolated_job -m rua_r06m.persistent_read_check same seven + foreign POST ack, incomplete response GET, missing request. Checks single POST/unknown and only read reconnection. Original QUERY1 unchanged.
I01-R06PACKS13 Monitor laptop isolated_job -m rua_r06m.suffix_unpack s13 fixed952ecc77 all130 submitted raw members plus original208 manifest, no simulation/model.
I01-R06SERA13 Monitor laptop isolated_job -m rua_r06m.serial_audit 13 original58 exchanges, live task boundary, all14 actual dispatches, original costs and unknown. Independent read-only.
I01-R06MID13 Monitor laptop isolated_job -m rua_r06m.intermediate12 13 per-close prefix physical windows and model historical input of original S013; check unknown [6,7], retain raw ending without success label, zero physics/model.
I01-R06HOME1 Monitor laptop isolated_job -m rua_r06m.home_analysis original local professional output vs legacy selection, unchanged image figures, original S012/S013 per-substep contact timelines, no model or physics. R05M-jobs/I01-R06HOME1.
I01-R06DELTA1 Monitor laptop isolated_job -m rua_r06m.scientist_delta pinned e474558e release edge helper actual S012/13 vs own independent raw data, peer fixture tests, peer independent ndimage complete M07 archive checker. Pure readonly; no peer acceptance impersonation/model/physics/server.
M03-R06CLIP1 Monitor laptop isolated_job -m rua_r06m.clip_service_probe sequential existing CLIPSeg CPU/CUDA resident workers behind unchanged local request-bound bridge. Twelve REGION1 originals plus one same-input repeat per backend, exact CPU probabilities vs old archive, GPU differences measured not silently accepted. Persist raw wire, progress, identity, output, cold/warm time and owned process release. Duplicate/cancel mismatch negative controls; no robot/policy/school/new downloads.

M03-R06CLIP2 Monitor laptop isolated_job -m rua_r06m.clip_service_probe same frozen CLIP1 design; CLIP1 stopped before any model load on transitive MuJoCo dependency. Extract unchanged pure identity helper for inference-only environment, no dependency install. Preserve CLIP1 error and original plan.
I01-R06SER14 Monitor laptop isolated_job -m rua_r06m.contrast14 readonly fixed 8bc341f3 original49/13 archived members, all hashes, S014/D006 2332 overlapping samples, per-object first release exception, authorization/control/unknown, wire/public response/cost and actual settled retreat. No Scientist evaluator import, new model or physics; retain unavailable full-qpos proof.

I01-R06SER14B Monitor laptop isolated_job -m rua_r06m.contrast14 same originals and criteria; SER14 audit expected full object pose but v2 intentionally publishes clearance/links only. Compare exact published projection; preserve original audit failure. No inference or physics.

I01-R06SER14C Monitor laptop isolated_job -m rua_r06m.contrast14 same criteria, correct two physical finger sides from original geometry IDs14/15 vs16/17, not count geometries as fingers. Preserve SER14B audit error. No physics/model.
I01-R06SER16 Monitor laptop isolated_job -m rua_r06m.contrast16 fixed 22f0024a S015/16 original archives and public decision extracts, actual load trajectory vs hand and contact IDs, all request and dispatch identities. Offline only, no dynamics or inference.
I01-R06DELIVERY16 Monitor laptop isolated_job -m rua_r06m.delivery16 archive 22f0024a S015/S016. Independently check exact tool outputs against original receipts, event order, accepted wires and snapshot body feedback before public claims. No new inference, physics or scoring.
I01-R06DELIVERY16B Monitor laptop isolated_job -m rua_r06m.delivery16 same original bytes. Initial strict whole-receipt equality failed. Preserve and enumerate every added/absent/changed field, match call and execution exactly. No physics or inference.
I01-R06REV17 Monitor laptop isolated_job -m rua_r06m.revision17 pinned d4268d57 S017 original archives, accepted wire and changed notes, opposed transport and withdrawal anchors. Read-only without model or physics.
I01-R06REV17B Monitor laptop isolated_job -m rua_r06m.revision17 same fixed S017. Resolve distinct drift anchors, verify saved note revisions and pixel channel change at common locations in original initial/side/new first images. No new model or integration.
I01-R06REV18 Monitor laptop isolated_job -m rua_r06m.revision17 18 archived 305a0bc0 S018 original samples, wire/plan direction retention, two distinct withdrawal and drift baselines. No new policy or dynamics.
I01-R06REC19 Monitor laptop isolated_job -m rua_r06m.recovery19 pinned 9defa603 S014–019 archived XML/contacts, independent pad-box nearest point and vertical clearance, S019 request, support rejection, actual lowering and successful release. Pure records and quaternion conversion, no simulation or inference.
I01-R06HAND8 Monitor laptop isolated_job -m rua_r06m.handoff8 pinned 6573c3ac D008 original subset and trace, D002 prefix hash, visual trigger, stale decision lineage, pad samples, finite difference versus endpoint velocity. No policy or dynamics.
I01-R06HAND8B Monitor laptop isolated_job -m rua_r06m.handoff8 read-only D008/D002. HAND8 incorrectly compared D002 entire trace digest including later motion against D008 prefix. Check D008 trace against full manifest, compare every portable a11 field except execution key to D002 through 110. D002 original prefix bytes not supplied. Preserve error.
I01-R06BLUE20 Monitor laptop isolated_job -m rua_r06m.blue20 fixed 59df15ca S020 and D009/10. Independently check same prefixes, original support, target-specific finger pairing, withheld second goal, archived physical records and received messages. No simulation or inference.
I01-R06BLUE20B Monitor laptop isolated_job -m rua_r06m.blue20. BLUE20 false premise no followup disproved in original wire, separate goal delivery from body dispatch. Add f4eafa72 D011, compare samples and count open vs withdrawal. No new model or dynamics.
I01-R06BLUE20C Monitor laptop isolated_job -m rua_r06m.blue20 f4eafa72 read-only. Parse active goal separately from appended initial history after BLUE20B parse failure
I01-R06REL6 Monitor laptop isolated_job -m rua_r06m.release_scope pinned Scientist 6e5136e3, isolated copied unittest fixtures original and five single-field mutations. Compare release receipts and a11, no replay, model, control or original writes.
I01-R06REL6B Monitor laptop isolated_job -m rua_r06m.release_scope . REL6 misread initialization null cmd, retain failure and select explicit release dictionaries only. Same five controls.
I01-R06COUNT6 Monitor laptop isolated_job -m rua_r06m.count_scope . Static no-import inventory pinned 674303c3 R05/R06 suite classes, methods and hooks. No suite execution, model or physics.
I01-R06LINE20 Monitor laptop isolated_job -m rua_r06m.lineage20 . Fixed 1ee21c73 tracer versus independent raw control evidence for S014–020. Eight S020 memory-only failure controls. No model, replay or file mutation.
I01-R06LINE20B Monitor laptop isolated_job -m rua_r06m.lineage20 . Add exact ID comparison and separate unbound status/name counts before attributing missing links. Same fixed archived input only.
I01-R06LINE20C Monitor laptop isolated_job -m rua_r06m.lineage20 . Compare recently published 11de9fbb samples S020 and D009 against raw records. Third run missing locally, no substitution. No inference or dynamics.
I01-R06LINE20D Monitor laptop isolated_job -m rua_r06m.lineage20 . LINE20C evidence write failed from variable typo, preserve failure. Same two samples, raw records only.
I01-R06LINE21 Monitor laptop isolated_job -m rua_r06m.lineage20 43f1fdcc . Same archived originals and mutations, only Scientist tracer varies. No model or physics.
I01-R06LINE22 Monitor laptop isolated_job -m rua_r06m.lineage20 cd50f5af . Same archived originals and mutations for second fixed tracer update. No model or physics.
I01-R06LINE23 Monitor laptop isolated_job -m rua_r06m.lineage20 6706bd79 . Original seven archives, eight prior mutations, check wall_ns and step denominators plus reversed controls where two values exist. No policy or physics.
I01-R06LINE23B Monitor laptop isolated_job -m rua_r06m.lineage20 6706bd79 . LINE23 mistyped sample digest failed, compare git show bytewise with source before correcting fixture digest. Same read-only scope.
M04-R06BODYPOST Monitor laptop isolated_job -m rua_r05m.b01_score /home/yjd/evorua-r06-observation/simulation/runs/3a05008bb2334555a399a04821e54b91 . Original frozen R05 scoring, developer BODYVIEW1 only, no model or physics.
I01-R06PHASE3 Monitor laptop isolated_job -m rua_r06m.phase_spans /home/yjd/evorua-r06-observation/simulation/runs/17d6dca97099416dbe196699ef623527 /home/yjd/evorua-r06-observation/simulation/runs/3a05008bb2334555a399a04821e54b91 /home/yjd/evorua-r06-i03-fixed/simulation/runs/50196b19cf954b949147f46382f3b97b . Reuse M03 Sample/evidence for both phases, original events cutoff before passive samples where available, report every separated interval, no outcome relabel or action.
I01-R06BOUND22 Monitor laptop isolated_job -m rua_r06m.boundary22 . Fixed Scientist release audit 9608a5e3 against S020 D009 D010 D011 original SHA and release target 21, terminal and scans, plus missing terminal/fingers, stale duplicate, empty key on temporary copies. No replacement of S021/S022, physics or model.
I01-R06COMPACT22 Monitor laptop isolated_job -m rua_r06m.compact22 . New fixed a9b719d9 S022 selected evidence, physical sample window, validity, stale history and answer time vs response inventory. SHA of packet only. No replay or grade change.
I01-R06BOUND22B Monitor laptop isolated_job -m rua_r06m.boundary22 bdec74a9 . Incremental check new Scientist summary with identical four raw cases and negative controls plus only-first-sample truncation, distinguish missing terminal and no first anomaly. No simulator or policy.
I01-R06TAIL22 Monitor local isolated_job -m rua_r06m.tails22 . New 76ad24cc S021/S022 selected IO+ledger tails, verify prior a9b719d9 overlap, receipt IDs, question of historical vs current state. No model, physical action or original replay.
I01-R06BOUND22C Monitor laptop isolated_job -m rua_r06m.boundary22 785121ca . Verify explicit non-assessment on 4 original plus 20 previous altered data summaries. No new model, physical actions or weakening.
I01-R06BOUND22D Monitor laptop isolated_job -m rua_r06m.boundary22 204ff4de . Follow-up on missing vs empty vs populated fingers using four original releases and prior 20 altered controls. No new physical or policy work.
I01-R06RAW22 Monitor local isolated_job -m rua_r06m.raw22 . c48a925b full portable S021 and S022 subsets. Verify actual emitted response, wire, identity, source digests, samples, target19 lift and transport, historical images and recovery authority after unknown. No replay, inference or new dispatch.
I01-R06RAW22B Monitor laptop isolated_job -m rua_r06m.raw22 . Original RAW22 failed on metadata before latch. Explicitly report only sample 6/14 missing contact_invalid_since vs compact null. Same wire and physics checks. No changes to release or grades.
I01-R06BOX22 Monitor local isolated_job -m rua_r06m.box22 . Original S022 empty first close and subsequent user-visible feedback vs second contact, D012/013 archived prefixes, changed fields, actual withdrawal and drift. No policy, control or physics run.
I01-R06HACCESS23 Monitor laptop isolated_job -m rua_r06m.history_access23 . Fixed 2dbccfce memory seed and six archived source commands, exact query visibility controls vs object names and fault phrases with S022 actual tool schema. No S023 exposure assumption, VLM, physics or production state.
I01-R06MEMCTRL Monitor laptop isolated_job -m rua_r06m.memory_counter . Fixed 2dbccfce isolated synthetic messages, HACCESS23 actual seed copy. Check matched and empty retrieval, omissions, duplicates, content, eligibility, ordering, condition. No policy, dynamics or Scientist edits.
I01-R06RAW23 Monitor isolated_job laptop -m rua_r06m.raw23 . Independent R06S023 9f996a3d paired physical, seed, all requests and release evidence. No inference, simulation or reissue.
I01-R06CAT24 Monitor laptop isolated_job -m rua_r06m.catalogue24 . e395f054 exact Catalogue mixin on S023 archived tools and independent journal copy. Disabled, frozen, sentinel metadata and new-instance controls. No model, integration or dynamics.
I01-R06PROBE14 Monitor laptop isolated_job -m rua_r06m.probe14 . Read-only 9f996a3d original S023 and e44ed85e D014 isolated requests, history, metadata provenance, context and usage. No tool calls or inference.
I01-R06AIRPRE1 Monitor laptop isolated_job -m rua_r06m.air_prior . S014-023 fixed prior logs against a0b73f04 aired trigger opportunity, independently check previous terminal pad/table, displacements and remaining periodic slots. No physical replay/model or score change.
I01-R06SIGNAL1 Monitor laptop isolated_job -m rua_r06m.signal_review 24 25 26 27 28 29 30 . Fixed c188dd31 S024–026, 5b457c31 S027–030; independently reconcile raw archived requests, historical opinions, exposure, realized motion, contacts, task anchors and unknown isolation. Developer analysis, no inference or physics replay; report alternative explanations and no supervision.
I01-R06SIGNAL2 Monitor laptop isolated_job -m rua_r06m.signal_review 24 25 26 27 28 29 30 . Bind executed plan references to the actual preview and body state after SIGNAL1 rejected aliases. Read-only archived records, no policy, dynamics or replay.
I01-R06SIGNAL3 Monitor laptop isolated_job -m rua_r06m.signal_review 24 25 26 27 28 29 30 . Separate full historical frames from detail captions and center lift from geometric clearance after SIGNAL2. Read-only archived records, no policy, dynamics or replay.
I01-R06SIGNAL4 Monitor laptop isolated_job -m rua_r06m.signal_review 25 26 27 28 29 30 . Resolve exposure-time versus eventual contact in the six original opinions irrespective of placement success. Read-only archived records, no policy, dynamics or replay.
I01-R06SIGNAL5 Monitor laptop isolated_job -m rua_r06m.signal_review 31 . Read-only S031 df91ab93 archive, verify actual two input windows, session boundary and physical continuity, same cube, contact, transport, return, pull offered vs used, exposure and costs. No simulation, policy, school or replay.
I01-R06SIGNAL6 Monitor laptop isolated_job -m rua_r06m.signal_review 31 30 27 . Incremental asset attempt vs actual receipt, same-ref later dispatch, exact cited primary snapshot and both drift anchors. S030/027 compare saved vs rejected only. Read-only originals, no policy, simulation or reissue.
I01-R06FRAME1 Monitor laptop isolated_job -m rua_r06m.signal_review 32 33 . I04/07 c3470947 S032 S033. Only original archive, hash, physical timeline, dual image delivery, actual next action vs full net movement and note receipt. No new inference or simulation.
I01-R06BHAND1 Monitor isolated_job laptop -m rua_r06m.b_handoff 34 35 . 5f9c0864 archive, original c3ce3725 trials. Raw pair, pose, clock, ledger and physical effects, no replay.
I01-R06BHAND2 Monitor isolated_job laptop -m rua_r06m.b_handoff 36 37 38 39 . B02 71558f5c increment. Reuse original subsets only. Check actual projection and bytes, timing, receipt and unknown vs interrupted, first contact, all outcomes, no re-execution.
I01-R06BCTX1 Monitor isolated_job laptop -m rua_r06m.b_context_review . B04 71558f5c S023 21–66 public prefix event identities, tool retention and variant bytes at 10 windows, D014 real accepted prompts. No inference or local tokenizer. Do not infer behavior from projection.
I01-R06BCROSS1 Monitor isolated_job laptop -m rua_r06m.b_increment . Finish B02 and B04 paired review at 71558f5c. Same six original subsets, compare delivered clocks and costs with published values, S037 closure receipts and S038 available evidence across main context switch. No inference or motion.
