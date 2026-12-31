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

M01-R07P1 [Monitor][HC] R07-A A03 read-only opinion and delayed delivery protocol. Original optional MotionReview envelope on Single/Pair. Exercise pending, later write and task change, refused attempt reusing ordinal, no-sample boundary, writer and archive faults, original capabilities. Unit fixtures only, no model or physics.

Local isolated unit evorua-R05M-M01-R07P1 on laptop with the existing isolated_job.py, fixed source at launch, command -m unittest -v rua_r07m.test_pull rua_r06m.test_continuation. Logs, source and outcome under R05M-jobs/M01-R07P1. No retries, school services, training, real robot or production.

M01-R07P2 [Monitor][HC] R07-A A03 offline counterfactual on S023, BPLACE1 and earlier semantic watch. Reorder callback completion only, compare same-state delivery before/after instruction changes. Verify camera packets, transient changes, repeated explicit requests after coalescence, separated per-consumer receipts and mixed basis. No physical execution, inference or new cost. Retain all three outputs.

Local isolated unit evorua-R05M-M01-R07P2 on laptop with the existing isolated_job.py, fixed source at launch, command -m rua_r07m.replay ~/evorua-sim-runtime/R05M-sources/R06S023 ~/evorua-sim-runtime/R05M-jobs/M05-R06BPLACE1/stage/simulation/runs/52ab9500e858494c8a682275757911ec ~/evorua-r06-observation/simulation/runs/aa07a2fa5283444f83fe42083330c817. Logs, source and outcome under R05M-jobs/M01-R07P2. No retries, school services, training, real robot or production.

M01-R07P3 [Monitor][HC] R07-A P2 missing the inherited R01/a0/views.json at import, no replay reached. Use original local R05M-sources/R01/a0 during import only. Exact same three P2 comparisons, no physics or model.

Local isolated unit evorua-R05M-M01-R07P3 on laptop with the existing isolated_job.py, fixed source at launch, command -m rua_r07m.replay ~/evorua-sim-runtime/R05M-sources/R06S023 ~/evorua-sim-runtime/R05M-jobs/M05-R06BPLACE1/stage/simulation/runs/52ab9500e858494c8a682275757911ec ~/evorua-r06-observation/simulation/runs/aa07a2fa5283444f83fe42083330c817. Logs, source and outcome under R05M-jobs/M01-R07P3. No retries, school services, training, real robot or production.

M01-R07P4 [Monitor][HC] R07-A P1 protocol regression after Scientist 3.10 portability feedback. No policy change. Local Python 3.12, no implication of execution on other interpreters.

Local isolated unit evorua-R05M-M01-R07P4 on laptop with the existing isolated_job.py, fixed source at launch, command -m unittest -v rua_r07m.test_pull rua_r06m.test_continuation. Logs, source and outcome under R05M-jobs/M01-R07P4. No retries, school services, training, real robot or production.

M05-R07W1 [Monitor][HC] R07-A A03/A04 on top of integrated dc1e526c, one isolated local MuJoCo OpenArm single-block BPLACE1 developer control, no model or live service. Keep BPLACE1 original actions, overlay opt-in dual observation digest on each write, explicit queries after subscription closure. Compare cross-task/cross-operation scope, original versus received RGB, response and physical arrays. No waiting on opinion, no retry or retarget if interrupted. No autonomy or independent success credit. Native output in simulation/runs/<run> preserved, approximately 120 MiB. Use existing b01_score after exit only.

Local isolated unit evorua-R05M-M05-R07W1 on laptop with the existing isolated_job.py, fixed source at launch, command -m rua_r07m.witness ~/evorua-sim-runtime/R05M-jobs/M05-R06BPLACE1/stage/simulation/runs/52ab9500e858494c8a682275757911ec. Logs, source and outcome under R05M-jobs/M05-R07W1. No retries, school services, training, real robot or production.

M05-R07W2 [Monitor][HC] R07-A Independent endpoint of W1 developer fixture only, after physical exit. Unchanged b3650364 B01 grader cuts off passive tail. Keep stage, support, release, withdrawal, lateral displacement and raw results separate. No new dynamics or model.

Local isolated unit evorua-R05M-M05-R07W2 on laptop with the existing isolated_job.py, fixed source at launch, command -m rua_r05m.b01_score runs/a9886cb44e8a4f949b40971cf7ff0376. Logs, source and outcome under R05M-jobs/M05-R07W2. No retries, school services, training, real robot or production.

I01-R07V1 [Monitor][HC] R07-A A04 offline independent audit of the three fixed Scientist subsets at dc1e526c from frozen 1ef33418. Verify bytes, registered tasks, camera-state and delivered pixels, actual model calls, decisions, authorizations, inputs, scan coverage, box motion and interruption. Inspect RGB-D projected 21 center for all frames, no model/evaluation feedback, no physical replay. Preserve all arms and missing evidence.

Local isolated unit evorua-R05M-I01-R07V1 on laptop with the existing isolated_job.py, fixed source at launch, command -m rua_r07m.panda ~/evorua-sim-runtime/R05M-sources/R07S001 ~/evorua-sim-runtime/R05M-sources/R07S002 ~/evorua-sim-runtime/R05M-sources/R07S003. Logs, source and outcome under R05M-jobs/I01-R07V1. No retries, school services, training, real robot or production.

I01-R07V2 [Monitor][HC] R07-A V1 exposed a false assumption by Monitor. Gripper and lower_until_support have no top-level actual_steps. Verify physical_feedback start/end/actual, original step_scope including nulls and audit, no imputation or skip. Same fixed offline evidence and checks.

Local isolated unit evorua-R05M-I01-R07V2 on laptop with the existing isolated_job.py, fixed source at launch, command -m rua_r07m.panda ~/evorua-sim-runtime/R05M-sources/R07S001 ~/evorua-sim-runtime/R05M-sources/R07S002 ~/evorua-sim-runtime/R05M-sources/R07S003. Logs, source and outcome under R05M-jobs/I01-R07V2. No retries, school services, training, real robot or production.

I01-R07V3 [Monitor][HC] R07-A Targeted offline follow-up to V2 only. All recorded close windows including failed attempts, projection and actual delivery, changed frame under old caption tamper control on copy, mixed batches, post-interruption authority and historical index. Derive orientation-free pad clearance bounds from original collision solids. No trajectory or new trial.

Local isolated unit evorua-R05M-I01-R07V3 on laptop with the existing isolated_job.py, fixed source at launch, command -m rua_r07m.counterexamples ~/evorua-sim-runtime/R05M-jobs/I01-R07V2 ~/evorua-sim-runtime/R05M-sources/R07S001 ~/evorua-sim-runtime/R05M-sources/R07S002 ~/evorua-sim-runtime/R05M-sources/R07S003. Logs, source and outcome under R05M-jobs/I01-R07V3. No retries, school services, training, real robot or production.

I01-R07V4 [Monitor][HC] R07-A V3 stopped at an undefined variable while reading the XML. Index geometry by world then body, check all actual box shapes and local transforms. Same V3/V2 originals, no new interaction.

Local isolated unit evorua-R05M-I01-R07V4 on laptop with the existing isolated_job.py, fixed source at launch, command -m rua_r07m.counterexamples ~/evorua-sim-runtime/R05M-jobs/I01-R07V2 ~/evorua-sim-runtime/R05M-sources/R07S001 ~/evorua-sim-runtime/R05M-sources/R07S002 ~/evorua-sim-runtime/R05M-sources/R07S003. Logs, source and outcome under R05M-jobs/I01-R07V4. No retries, school services, training, real robot or production.

I01-R07V5 [Monitor][HC] R07-A Read the frozen three A04 bundles only. Test whether end-stamped EEF values equal the terminal or any pre-integration site value at each step, keeping ties and unmatched cases. No inference of optical time, motion error or failure causality.

Local isolated unit evorua-R05M-I01-R07V5 on laptop with the existing isolated_job.py, fixed source at launch, command -m rua_r07m.phase ~/evorua-sim-runtime/R05M-sources/R07S001 ~/evorua-sim-runtime/R05M-sources/R07S002 ~/evorua-sim-runtime/R05M-sources/R07S003. Logs, source and outcome under R05M-jobs/I01-R07V5. No retries, school services, training, real robot or production.

I01-R07V6 [Monitor][HC] R07-A V5 stopped on Monitor loader assuming identical session and run. Resolve the single actual ledger in each container. Same predicate on all three archived logs, no signal or optical inference, no new physical or model call.

Local isolated unit evorua-R05M-I01-R07V6 on laptop with the existing isolated_job.py, fixed source at launch, command -m rua_r07m.phase ~/evorua-sim-runtime/R05M-sources/R07S001 ~/evorua-sim-runtime/R05M-sources/R07S002 ~/evorua-sim-runtime/R05M-sources/R07S003. Logs, source and outcome under R05M-jobs/I01-R07V6. No retries, school services, training, real robot or production.

I01-R07J1 [Monitor][HC] R07-A Final integration control on dc1e526c plus Monitor candidate in one Python process. Exercise unchanged paired/latest/stream/signal/watch plus OpenArm continuation and pull. Load legacy Panda views from the existing read-only location before restoring cwd. Offline fixture tests only, no outcomes inferred.

Local isolated unit evorua-R05M-I01-R07J1 on laptop with the existing isolated_job.py, fixed source at launch, command -c 'import os,unittest; start=os.getcwd(); os.chdir(os.path.expanduser("~/evorua-sim-runtime/R05M-sources/R01/a0")); import rua_r07.test_pair,rua_r06.test_latest,rua_r06.test_stream,rua_r06.test_signal,rua_r06.test_watch; os.chdir(start); unittest.main(module=None)' -v rua_r07.test_pair rua_r06.test_latest rua_r06.test_stream rua_r06.test_signal rua_r06.test_watch rua_r07m.test_pull rua_r06m.test_continuation. Logs, source and outcome under R05M-jobs/I01-R07J1. No retries, school services, training, real robot or production.

M02-R07BH1 [Monitor][HC] R07-B Project on the original R07S001..3 and read the archived C timestamps without clock conversion. Compare unchanged unrelated requests, invalid reads and valid namespaces. Synthetic counterchecks only. No policy or physics.

Local isolated unit evorua-R05M-M02-R07BH1 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.check_addresses. Logs, source and outcome under R05M-jobs/M02-R07BH1. No automatic retries, school, training, real robot or production.

M01-R07BD1 [Monitor][HC] R07-B First historical comparison, no physical writes. Local resident CLIPSeg CUDA port 19308, no policy. R07S002 agentview published 70/75 red and blue. Same original D415 red block query on delayed last Inbox vs peak normalized co-visible chromatic change (all rows retained including D435 motion). Existing R04 E05 change/constant/other/same-color and W1. Compare visible region responses with original exposure times, no outcome-based threshold changes. All poses and prompts frozen.

Local isolated unit evorua-R05M-M01-R07BD1 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.archive. Logs, source and outcome under R05M-jobs/M01-R07BD1. No automatic retries, school, training, real robot or production.

M05-R07BL1 [Monitor][HC] R07-B New OpenArm developer mediation control under rua_r07bm/PROTOCOL.md. West pulse, original late latest semantics, local resident CLIPSeg CUDA loopback 19308 only. Save native simulation/runs/<id>, decisions, service and score separately.

Local isolated unit evorua-R05M-M05-R07BL1 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.transfer latest west pulse. Logs, source and outcome under R05M-jobs/M05-R07BL1. No automatic retries, school, training, real robot or production.

[Monitor][HC] R07-B transfer contrasts per rua_r07bm/PROTOCOL.md, identical c68511de bodies and model. Each is a separate local isolated developer job via isolated_job.py. No scheduling on unknown or cross-writer restart. Use existing CUDA 19308 loopback in that unit, release and inspect before next ID. Fixed code and command in each R05M-jobs/<tag>/request. Outputs there plus simulation/runs/<run>. Operator at development console. Do not score as language model policy. New IDs only, retain failures.

M05-R07BL2 evorua-R05M-M05-R07BL2 -m rua_r07bm.transfer change west pulse
M05-R07BL3 evorua-R05M-M05-R07BL3 -m rua_r07bm.transfer latest east pulse
M05-R07BL4 evorua-R05M-M05-R07BL4 -m rua_r07bm.transfer change east pulse
M05-R07BL5 evorua-R05M-M05-R07BL5 -m rua_r07bm.transfer change west constant
M05-R07BL6 evorua-R05M-M05-R07BL6 -m rua_r07bm.transfer change west other
M05-R07BL7 evorua-R05M-M05-R07BL7 -m rua_r07bm.transfer latest west stays
M05-R07BL8 evorua-R05M-M05-R07BL8 -m rua_r07bm.transfer prefetch west pulse
M05-R07BL9 evorua-R05M-M05-R07BL9 -m rua_r07bm.transfer prefetch east pulse

M05-R07BL2 at 2c71d756 exited 1 while binding the loopback service before startup. No model, no simulator, no submission. Prior worker release verified, local sockets in TIME_WAIT. Preserve BL2. One new ID BL2R and isolated transport ports for the unstarted records above, otherwise identical. No action replay or shared service changes.

M05-R07BL3 evorua-R05M-M05-R07BL3 -m rua_r07bm.transfer latest east pulse --port 19313
M05-R07BL4 evorua-R05M-M05-R07BL4 -m rua_r07bm.transfer change east pulse --port 19314
M05-R07BL5 evorua-R05M-M05-R07BL5 -m rua_r07bm.transfer change west constant --port 19315
M05-R07BL6 evorua-R05M-M05-R07BL6 -m rua_r07bm.transfer change west other --port 19316
M05-R07BL7 evorua-R05M-M05-R07BL7 -m rua_r07bm.transfer latest west stays --port 19317
M05-R07BL8 evorua-R05M-M05-R07BL8 -m rua_r07bm.transfer prefetch west pulse --port 19318
M05-R07BL9 evorua-R05M-M05-R07BL9 -m rua_r07bm.transfer prefetch east pulse --port 19319
M05-R07BL2R evorua-R05M-M05-R07BL2R -m rua_r07bm.transfer change west pulse --port 19312

I01-R07BE1 [Monitor][HC] R07-B Read-only initial receipt and independent outcome verification on BL1/BL2R and BL3, before passive observation. Local evaluation only with original raw files. Check conservative response label separation and exact first prefix.

Local isolated unit evorua-R05M-I01-R07BE1 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.effects BL1 BL2R BL3. Logs, source and outcome under R05M-jobs/I01-R07BE1. No automatic retries, school, training, real robot or production.

I01-R07BE2 [Monitor][HC] R07-B First two pairs, read-only physical score and native request reconstruction. E1 int64 serialization failed. Cast slice indexes to Python integers, no score condition changed.

Local isolated unit evorua-R05M-I01-R07BE2 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.effects BL1 BL2R BL3 BL4. Logs, source and outcome under R05M-jobs/I01-R07BE2. No automatic retries, school, training, real robot or production.

M05-R07BL5 was registered constant. The inherited ordinary profile overwrote the test-only condition and the recorded material actually pulsed. Keep the entire mismatched case, excluded from condition contrasts. BL1, BL2R, BL3, BL4 were correctly delivered pulses despite that metadata error. Old generic native model labels in registration are not proof of policy inference. Check all raw material traces and actual service requests. BL6–9 as registered above with the isolated attribute. No scoring or controller change.

M05-R07BL5R evorua-R05M-M05-R07BL5R -m rua_r07bm.transfer change west constant --port 19320 . New negative control in a new scene, fresh loopback worker. Same original role, logs, evidence and exclusions.

I01-R07BE3 [Monitor][HC] R07-B E2 exit0, output lacks XY error because of inherited test fixture profile. Verify physical stimulus from raw material records, score XY as originally declared, retain mismatch and mislabel. No new model/physical writes.

Local isolated unit evorua-R05M-I01-R07BE3 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.effects BL1 BL2R BL3 BL4 BL5. Logs, source and outcome under R05M-jobs/I01-R07BE3. No automatic retries, school, training, real robot or production.

I01-R07BE4 [Monitor][HC] R07-B All physical cases per PROTOCOL. Preserve BL5 as mismatch. Test paired prefix, selected image byte equality and outcomes under explicit request vs prefetch. A renderer discrepancy is an explicit negative. No models or writes.

Local isolated unit evorua-R05M-I01-R07BE4 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.effects BL1 BL2R BL3 BL4 BL5 BL5R BL6 BL7 BL8 BL9. Logs, source and outcome under R05M-jobs/I01-R07BE4. No automatic retries, school, training, real robot or production.

I01-R07BE5 [Monitor][HC] R07-B E4 produced all ten run audits then failed paired raw metadata equality, preserve it. Independently report exact metadata, material, pixels, motion, state and outcome equality dimensions for every pair. No new inference or control.

Local isolated unit evorua-R05M-I01-R07BE5 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.paired_effects. Logs, source and outcome under R05M-jobs/I01-R07BE5. No automatic retries, school, training, real robot or production.

I01-R07BX1 [Monitor][HC] R07-B Independent archive audit, original ea44ca5c and A archive. All 4 natural trials, 2 history probes and 2 physical counterfactuals. Reconstruct from raw bytes without using published scores. No robot, model calls or integration steps.

Local isolated unit evorua-R05M-I01-R07BX1 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.cross. Logs, source and outcome under R05M-jobs/I01-R07BX1. No automatic retries, school, training, real robot or production.

I01-R07BX2 [Monitor][HC] R07-B For all four archived S calls compare original note attempts to accepted saves. Replay R06 NoteBatch on each frozen packet and isolate only note persistence for safe parse positives. Assert no sibling execution or task migration, busy/duplicate/unknown controls. Recheck two-finger clearance against original pad dimensions. Zero inference, simulator, control or shared writes. Inputs ea44ca5c plus X1.

Local isolated unit evorua-R05M-I01-R07BX2 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.drafts. Logs, source and outcome under R05M-jobs/I01-R07BX2. No automatic retries, school, training, real robot or production.

I01-R07BX3 [Monitor][HC] R07-B X2 stopped on legacy relative views import before replay. Load same pinned a0-views as H1. Same four packets sets, custody and geometry checks. Nothing dispatched.

Local isolated unit evorua-R05M-I01-R07BX3 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.drafts. Logs, source and outcome under R05M-jobs/I01-R07BX3. No automatic retries, school, training, real robot or production.

I01-R07BX4 [Monitor][HC] R07-B X3 assumed current snapshot for standalone draft too. S103.12 saved from history only. Keep snapshot null and reconcile with actual note provenance, preserve frozen-view requirement for mixed batch probe. Original X2 scope, no policies or writes to archives.

Local isolated unit evorua-R05M-I01-R07BX4 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.drafts. Logs, source and outcome under R05M-jobs/I01-R07BX4. No automatic retries, school, training, real robot or production.

M01-R07BW2 [Monitor][HC] R07-B On the frozen BL8 first operation replay its actual D415 publications to a new index attached by the following task. Expect unchanged selectable addresses and no authorization. Check whether the second consumer is wrongly named producer of the earlier exposure. No simulator or inference. Original frames read-only.

Local isolated unit evorua-R05M-M01-R07BW2 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.backlog. Logs, source and outcome under R05M-jobs/M01-R07BW2. No automatic retries, school, training, real robot or production.

M01-R07BW3 [Monitor][HC] R07-B Same BL8 prefix with unbound task, synthetic windows on copied gaps, identity, altered bytes and timing, plus speculative scheduling checks. Covers normal caller, data copy only, no new model or control. Real follow-up attribution to be independently checked with BL10/11.

Local isolated unit evorua-R05M-M01-R07BW3 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.test_read. Logs, source and outcome under R05M-jobs/M01-R07BW3. No automatic retries, school, training, real robot or production.

[Monitor][HC] R07-B BL10/11. Fixed same source at registration. Laptop standalone user services via simulation/rua_r05m/isolated_job.py, logs + specialist receipts under ~/evorua-sim-runtime/R05M-jobs/<ID>/, raw run pointed to by run in that directory. Developer conditional OpenArm simulation, one original held load, two separate optical layouts. Compare to BL2R/4 on demand and BL8/9 immediate prefetch. See rua_r07bm/PROTOCOL.md. Only local CLIPSeg via verified resident, isolated single writer, serial trials, no model policy, outside service, school, training or hardware. Do not reissue unknowns or retry.

M05-R07BL10 evorua-R05M-M05-R07BL10 -m rua_r07bm.transfer deferred west pulse --port 19320
M05-R07BL11 evorua-R05M-M05-R07BL11 -m rua_r07bm.transfer deferred east pulse --port 19321

I01-R07BE6 [Monitor][HC] R07-B Reconcile deferred BL10 and BL11 vs the archived immediate and explicit conditions. Use every physical run with the same sample definitions, match each forward to the measured publication prefix, including unused work. Report both unit and interaction clocks, expert cost, images and physical effects. Read-only.

Local isolated unit evorua-R05M-I01-R07BE6 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.schedule. Logs, source and outcome under R05M-jobs/I01-R07BE6. No automatic retries, school, training, real robot or production.

M01-R07BW4 [Monitor][HC] R07-B Real isolated two-camera same-time witness with two task changes and repeated text, later attach, subscription replacement and stop. Verify delivered original pixels, provenance triples and zero operations before passive tail. Native simulation initialisation only. No VLM, specialist, network or motion tool.

Local isolated unit evorua-R05M-M01-R07BW4 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.boundary. Logs, source and outcome under R05M-jobs/M01-R07BW4. No automatic retries, school, training, real robot or production.

I01-R07BE7 [Monitor][HC] R07-B Apply A phase check to all four B raw ledgers. On 19 measured points, test translation-only sign sensitivity to site vs packet. Isolate W4 and matched BL archived pixel, input tensor, decoded map, component, intent and effect differences when BL11 is not byte-identical to BL9. Reuse E6, W4 and X1. Zero calls or integrations.

Local isolated unit evorua-R05M-I01-R07BE7 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.resolution. Logs, source and outcome under R05M-jobs/I01-R07BE7. No automatic retries, school, training, real robot or production.

I01-R07BE8 [Monitor][HC] R07-B Independent reproduction of all 105 archived dual publication ranks vs 3a783e38 and actual preflight prefix plus received subset. Transfer the same consecutive ranking to recorded D415, all twelve raw trials bound at their read watermarks, and report whether either endpoint falls in each intervention. Include no-change, wrong-referent and registration mismatch. No new policy, model, integration or write.

Local isolated unit evorua-R05M-I01-R07BE8 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.prefix. Logs, source and outcome under R05M-jobs/I01-R07BE8. No automatic retries, school, training, real robot or production.

I01-R07BJ1 [Monitor][HC] R07-B Final B-I01 incremental interface check. Overlay pinned 3a783e38 modules read-only without changing an entry point. Check optional adapters preserve Single and Pair tools, writes, receipts during partial stream teardown, clocks, address module and joint regression suites. Zero inference, physics or dispatch. No new trial.

Local isolated unit evorua-R05M-I01-R07BJ1 on laptop with existing isolated_job.py, fixed source at launch, command -m rua_r07bm.joint. Logs, source and outcome under R05M-jobs/I01-R07BJ1. No automatic retries, school, training, real robot or production.

M01-R07CG1 [Monitor][HC] R07-C Panda optional camera gallery on 3a783e38 overlay and pre-existing B originals, both cameras at the four original first relevant request boundaries, unknown + published/missing/mixed controls. Verify each tile source and exact legacy pixels. Read-only diagnostic, no new agent, service or physical steps.

Local isolated unit evorua-R05M-M01-R07CG1 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.replay_gallery. Logs, source and outcome under R05M-jobs/M01-R07CG1. No automatic retries, school, training, external models, hardware or production.

M05-R07CL1 [Monitor][HC] R07-C Two user windows in OpenArm simulator. Developer global read on west pulse with unrelated table colour pulse. See C PROTOCOL. Resident CLIPSeg on one owned local port only. Check late selection, overlap, actual first write, support, cost, retained failures.

Local isolated unit evorua-R05M-M05-R07CL1 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.late global west pulse --flash --port 19331. Logs, source and outcome under R05M-jobs/M05-R07CL1. No automatic retries, school, training, external models, hardware or production.

M05-R07CL1R [Monitor][HC] R07-C Two user windows in OpenArm simulator. Developer global read on west pulse with unrelated table colour pulse. See C PROTOCOL. Resident CLIPSeg on one owned local port only. Check late selection, overlap, actual first write, support, cost, retained failures. L1 exited before first control, initial body integration precedes the started callback. Default optical disturbance to off until the callback sets condition. New attempt; zero old inference or write to resume.

Local isolated unit evorua-R05M-M05-R07CL1R on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.late global west pulse --flash --port 19332. Logs, source and outcome under R05M-jobs/M05-R07CL1R. No automatic retries, school, training, external models, hardware or production.

M05-R07CL2 [Monitor][HC] R07-C Two user windows in OpenArm simulator. Developer local read on west pulse with unrelated table colour pulse. See C PROTOCOL. Resident CLIPSeg on one owned local port only. Check late selection, overlap, actual first write, support, cost, retained failures.

Local isolated unit evorua-R05M-M05-R07CL2 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.late local west pulse --flash --port 19333. Logs, source and outcome under R05M-jobs/M05-R07CL2. No automatic retries, school, training, external models, hardware or production.

M05-R07CL3 [Monitor][HC] R07-C Two user windows in OpenArm simulator. Developer prepared read on west pulse with unrelated table colour pulse. See C PROTOCOL. Resident CLIPSeg on one owned local port only. Check late selection, overlap, actual first write, support, cost, retained failures.

Local isolated unit evorua-R05M-M05-R07CL3 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.late prepared west pulse --flash --port 19334. Logs, source and outcome under R05M-jobs/M05-R07CL3. No automatic retries, school, training, external models, hardware or production.

M05-R07CL4 [Monitor][HC] R07-C Two user windows in OpenArm simulator. Developer prepared read on east pulse with unrelated table colour pulse. See C PROTOCOL. Resident CLIPSeg on one owned local port only. Check late selection, overlap, actual first write, support, cost, retained failures.

Local isolated unit evorua-R05M-M05-R07CL4 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.late prepared east pulse --flash --port 19335. Logs, source and outcome under R05M-jobs/M05-R07CL4. No automatic retries, school, training, external models, hardware or production.

M05-R07CL5 [Monitor][HC] R07-C Two user windows in OpenArm simulator. Developer local read on east pulse with unrelated table colour pulse. See C PROTOCOL. Resident CLIPSeg on one owned local port only. Check late selection, overlap, actual first write, support, cost, retained failures.

Local isolated unit evorua-R05M-M05-R07CL5 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.late local east pulse --flash --port 19336. Logs, source and outcome under R05M-jobs/M05-R07CL5. No automatic retries, school, training, external models, hardware or production.

M05-R07CL6 [Monitor][HC] R07-C Two user windows in OpenArm simulator. Developer global read on east pulse with unrelated table colour pulse. See C PROTOCOL. Resident CLIPSeg on one owned local port only. Check late selection, overlap, actual first write, support, cost, retained failures.

Local isolated unit evorua-R05M-M05-R07CL6 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.late global east pulse --flash --port 19337. Logs, source and outcome under R05M-jobs/M05-R07CL6. No automatic retries, school, training, external models, hardware or production.

I01-R07CX1 [Monitor][HC] R07-C Independent original packet checks for S201 S202 and S203 before score interpretation. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CX1 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.panda_region pair stopped. Logs, source and outcome under R05M-jobs/I01-R07CX1. No automatic retries, school, training, external models, hardware or production.

I01-R07CX2 [Monitor][HC] R07-C Preserve exact S202 untracked analysis paths that broke X1 clean-tree assumption. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CX2 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.panda_region pair stopped. Logs, source and outcome under R05M-jobs/I01-R07CX2. No automatic retries, school, training, external models, hardware or production.

M05-R07CL7 [Monitor][HC] R07-C Two user windows in OpenArm simulator. Developer prepared read on west constant with unrelated table colour pulse. See C PROTOCOL. Resident CLIPSeg on one owned local port only. Check late selection, overlap, actual first write, support, cost, retained failures. No change to green marker, table flash only.

Local isolated unit evorua-R05M-M05-R07CL7 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.late prepared west constant --flash --port 19338. Logs, source and outcome under R05M-jobs/M05-R07CL7. No automatic retries, school, training, external models, hardware or production.

I01-R07CX3 [Monitor][HC] R07-C Separate original unknown dispatch evidence from clean-trajectory checker that rejected the nine contact flags. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CX3 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.panda_region stopped. Logs, source and outcome under R05M-jobs/I01-R07CX3. No automatic retries, school, training, external models, hardware or production.

M05-R07CL8 [Monitor][HC] R07-C Two user windows in OpenArm simulator. Developer latest read on east stays with unrelated table colour pulse. See C PROTOCOL. Resident CLIPSeg on one owned local port only. Check late selection, overlap, actual first write, support, cost, retained failures. Explicit late query on most recent frame with continuing marker as positive control; compare L9 prepared.

Local isolated unit evorua-R05M-M05-R07CL8 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.late latest east stays --flash --port 19339. Logs, source and outcome under R05M-jobs/M05-R07CL8. No automatic retries, school, training, external models, hardware or production.

M05-R07CL9 [Monitor][HC] R07-C Two user windows in OpenArm simulator. Developer prepared read on east stays with unrelated table colour pulse. See C PROTOCOL. Resident CLIPSeg on one owned local port only. Check late selection, overlap, actual first write, support, cost, retained failures. Persistent control. Matched to L8. No benefit assumed.

Local isolated unit evorua-R05M-M05-R07CL9 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.late prepared east stays --flash --port 19340. Logs, source and outcome under R05M-jobs/M05-R07CL9. No automatic retries, school, training, external models, hardware or production.

I01-R07CY1 [Monitor][HC] R07-C Trace late questions through nine actual OpenArm raw sensor and contact streams. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CY1 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.late_check L1R L2 L3 L4 L5 L6 L7 L8 L9. Logs, source and outcome under R05M-jobs/I01-R07CY1. No automatic retries, school, training, external models, hardware or production.

I01-R07CY2 [Monitor][HC] R07-C Measure Y1 exact RGB-D mismatch across all matched sensor prefixes without changing acceptance. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CY2 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.sensitivity. Logs, source and outcome under R05M-jobs/I01-R07CY2. No automatic retries, school, training, external models, hardware or production.

I01-R07CX4 [Monitor][HC] R07-C Verify signal publication and natural evidence routes against all S204 and S205R requests and raw contacts. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CX4 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.flash 28e8092f R07S204 R07S205R. Logs, source and outcome under R05M-jobs/I01-R07CX4. No automatic retries, school, training, external models, hardware or production.

I01-R07CG2 [Monitor][HC] R07-C Carry Scientist 2e5d7dd1 native fit and test explicit projection coverage on S203 and S205R. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CG2 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.check_coverage. Logs, source and outcome under R05M-jobs/I01-R07CG2. No automatic retries, school, training, external models, hardware or production.

I01-R07CG3 [Monitor][HC] R07-C Repeat native projection contract after callback fix; no model, simulator or policy execution. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CG3 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.check_coverage. Logs, source and outcome under R05M-jobs/I01-R07CG3. No automatic retries, school, training, external models, hardware or production.

I01-R07CG4 [Monitor][HC] R07-C Replay native callback payload without archived envelope and verify G2 and G3 harness faults. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CG4 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.check_coverage. Logs, source and outcome under R05M-jobs/I01-R07CG4. No automatic retries, school, training, external models, hardware or production.

I01-R07CG5 [Monitor][HC] R07-C Check 631e2b58 at actual range parsing and actor boundary with original S205R exposures. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CG5 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.check_actor. Logs, source and outcome under R05M-jobs/I01-R07CG5. No automatic retries, school, training, external models, hardware or production.

I01-R07CX5 [Monitor][HC] R07-C Reconcile past_view images separately from motion-time records across all S207 requests. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CX5 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.past_views a6bbca4f R07S207. Logs, source and outcome under R05M-jobs/I01-R07CX5. No automatic retries, school, training, external models, hardware or production.

I01-R07CX6 [Monitor][HC] R07-C Check S207 actual no-gallery launch and per-turn schemas after X5 registered-condition counterexample. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CX6 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.past_views a6bbca4f R07S207. Logs, source and outcome under R05M-jobs/I01-R07CX6. No automatic retries, school, training, external models, hardware or production.

I01-R07CY3 [Monitor][HC] R07-C Verify latest and prepared change ranking on fixed inputs with explicit moving-view and damaged-file controls. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CY3 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.same_packets. Logs, source and outcome under R05M-jobs/I01-R07CY3. No automatic retries, school, training, external models, hardware or production.

I01-R07CY4 [Monitor][HC] R07-C Supply the actual change reader selection in the offline Y3 playback fixture and keep the same strict comparisons. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CY4 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.same_packets. Logs, source and outcome under R05M-jobs/I01-R07CY4. No automatic retries, school, training, external models, hardware or production.

I01-R07CX7 [Monitor][HC] R07-C Check S210 actual motion prior to gallery exposure as well as the unknown contact stop and delivery. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CX7 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.dispatch_history R07S210:de06d4ae. Logs, source and outcome under R05M-jobs/I01-R07CX7. No automatic retries, school, training, external models, hardware or production.

I01-R07CG6 [Monitor][HC] R07-C Verify optional labelled raster scale on original S210 packets and corner occlusion on synthetic cells. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CG6 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.check_labels. Logs, source and outcome under R05M-jobs/I01-R07CG6. No automatic retries, school, training, external models, hardware or production.

I01-R07CG7 [Monitor][HC] R07-C Recover coalesced task attribution using actual sensor ingress without altering held permissions or prepared pictures. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CG7 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.check_sources. Logs, source and outcome under R05M-jobs/I01-R07CG7. No automatic retries, school, training, external models, hardware or production.

I01-R07CG8 [Monitor][HC] R07-C Check the revised Scientist labels at displayed resolution against the full image and central signal in S210. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CG8 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.check_labels 81de53a1. Logs, source and outcome under R05M-jobs/I01-R07CG8. No automatic retries, school, training, external models, hardware or production.

M02-R07CD1 [Monitor][HC] R07-C Original L2 fixed-input reader competition per PROTOCOL.md. Real local resident CLIPSeg on GPU0 via private loopback 19338, no VLM or simulation. Three new read scopes, no contact, replay of commands or change to old evidence.

Local isolated unit evorua-R05M-M02-R07CD1 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.competition 19338. Logs, source and outcome under R05M-jobs/M02-R07CD1. No automatic retries, school, training, external models, hardware or production.

I01-R07CJ1 [Monitor][HC] R07-C Compose 81de53a1 region and history with Monitor provenance and optional OpenArm queries including original BL8 and adverse interior planes. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CJ1 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.joint. Logs, source and outcome under R05M-jobs/I01-R07CJ1. No automatic retries, school, training, external models, hardware or production.

I01-R07CJ2 [Monitor][HC] R07-C Supply pinned 81de53a1 flash module omitted from J1 overlay and retain the complete suite. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CJ2 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.joint. Logs, source and outcome under R05M-jobs/I01-R07CJ2. No automatic retries, school, training, external models, hardware or production.

I01-R07CX8 [Monitor][HC] R07-C Independently reconstruct the new bound from XML pad radii and nineteen measured point versus visible component extrema. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CX8 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.topology. Logs, source and outcome under R05M-jobs/I01-R07CX8. No automatic retries, school, training, external models, hardware or production.

I01-R07CX9 [Monitor][HC] R07-C Identify the actual collidable XML geometry among 13 coincident visual and placeholder copies and recheck original pad bounds. Read-only evidence or isolated tests, no model, simulator or policy execution.

Local isolated unit evorua-R05M-I01-R07CX9 on laptop using isolated_job.py, source pinned in request. Command -m rua_r07cm.topology. Logs, source and outcome under R05M-jobs/I01-R07CX9. No automatic retries, school, training, external models, hardware or production.

[Monitor][H] M03-R08D1 (R08 §5; school; no action dispatcher).
R05M-M03-S43 on GPU3: old S40 delta512 plus gate_rows. A separate process in the same detached unit compares the actual Torch RMS gate on four FP16 shapes before loading the worker.
R05M-M03-S44 on GPU1: old delta512 plus PyTorch expandable_segments; gate unchanged. No model input or allocator change in the gate arm. Both use R08 input logging. Compare S42 and historical 95 without redispatching either. Each arm has one fresh inference-only request derived from already received S40 turn 95. No 96, E05, automatic retry or third arm.
Deployment under experiments-lite/<ID> as tmux -L rua05m <ID> (bash run.sh), <ID>-watch (bash watch.sh), request.json, files.sha256, logs/exit, service receipts, progress, allocator and release evidence. Recheck old ready, template, token accounting and token sequence only where available; no capacity, physical, throughput or default change from a single sample. Runtime uses the S40 manifest and its guard, not the local older worker. Source of record for the two new files is the fixed revision named in R08 §8. Terminal failure and release are separate.

I01-R08E0 [Monitor][HC] Local systemd isolated_job.py -m rua_r08m.episode I01-R08E0 --check, registered layout, import and unchanged API check versus R06 Pair. No model or physics.

[Monitor][HC] M05-R08E1 isolated school-backed current OpenArm pair. Local evorua-R05M-M05-R08E1 runs -m rua_r08m.episode R05M-M05-R08E1 --vlm-port 19161 --semantic-port 19162 --deployment-file <M05-R08SITE1>/deployment.json --request-journal <M05-R08E1>/requests, fresh original simulation/runs/<id>. Preflight M05-R08SITE1, SSH35/36, POST1. Detached school R05M-M03-S45 GPU0 (S40 delta512 plus D1 gate, not production) and R05M-M01-SAM21 GPU2 (unchanged SAM20 worker) tmux rua05m, exact birth, read-only monitoring, guard, terminal and release audit. No in-flight retries. First task is 238940aa S001, secondary only on clean model handoff. See R08 §8 for assessment prior to launch.

I01-R08X1 [Monitor][HC] Local isolated_job.py -m rua_r08m.panda_review /dev/shm/evorua-r08-eval/R08S001. Independent evidence check on 0dc3be1b, no inference, no simulation.

I01-R08X2 [Monitor][HC] Same offline archive as X1. Keep device reset in scan coverage but do not give it a model call ID. No new execution.

I01-R08X3 [Monitor][HC] Inspect terminal projected references by execution from X2 and S001 same subset. Local read-only, no new execution.

M01-R08A1 [Monitor][HC] Offline read-only solver accounting on E1 original db7d1215b9f244dbb187dbd0acfcb5c2, -m rua_r08m.effects, no model, no integration.

[Monitor][HC] M01-R08A2 and M01-R08A3 · -m rua_r08m.bench rectangle / short respectively, laptop new isolated developer fixtures, native versus LimitOnContact, one independent instance per side per layout. No model, no resumption of E1. Same visible surface choice, first preview, intended place XY per pair. All release, load, collision, duration and final tracking checks retained. Evaluate equal pre-contact state, actual command change, force, retention, support, release, withdrawal, other object, strict guard and incomplete outcomes. No implied autonomous capability.

M01-R08A4 [Monitor][HC] New shift developer pair -m rua_r08m.bench shift. A2 pre-motion uncaught candidate_search_exhausted, A3 both interrupted at lift (keep both, do not repeat). Isolate lowering using the original yellow shape/pose with moved neighbor and a different fresh destination. Compare initial surface index with next search seeds only if the first read-only preview exhausted, no segmentation, no repeated physical request, no historical resume. Original paired criteria and guards. Mark non-reaching arms separately.

I01-R08E1V [Monitor][HC] Local -m rua_r08m.subset E1-run POST1 E1-journal, offline zip-free cross-review slice and service readback. No model, integration, mutation of originals or identity replay.

M01-R08A5 [Monitor][HC] -m rua_r08m.bench shift phase. Fresh isolated developer-only third arm for A4. A4 first-touch hold lost support by the end of dwell. Test pausing the *path clock* using only current support and opposed contacts, no skip, no new command or altered speed, original full stationary dwell after last increment, each substep guarded. Same paired criteria including extra time, support load, withdrawal and aborts. Previous stops remain terminal. Do not deploy on a robot.

I01-R08E2C [Monitor][HC] Laptop -m rua_r08m.e2 I01-R08E2C --check. Verify optional simulation launcher, unchanged tool schema, write rights and inherited dispatcher before fresh autonomous E2. No model or integration.

[Monitor][HC] M05-R08E2 registration before dispatch. Same E1 intents/criteria and unchanged native decision tools. Independent body, same initial target but different neighbor position/yaw, contact-clock candidate on protected placement only. Not a retry or re-dispatch. Causal paired developer test A4/A5 separate from this independent autonomous observation. No privileged scoring or new prompts. No second handoff without valid final and unlocked state. Local systemd isolated_job.py -m rua_r08m.e2 R05M-M05-R08E2 --vlm-port 19163 --semantic-port 19164 --deployment-file <M05-R08SITE2>/deployment.json --request-journal <M05-R08E2>/requests. Detached school S46 GPU0 gate and SAM22 GPU2 same models as E1; SITE2 preflight, forwards 37/38, POST2 archive using E1 checks. Preserve unknowns, no automatic retry, no real device.

I01-R08X4 [Monitor][HC] -m rua_r08m.quarantine /dev/shm/evorua-r08-eval/R08S004. Read-only independent review of Scientist a0d4d5c1 with original task, service inputs, 25-substep contact record and terminal isolation. No model, no resumption, no physics.

I01-R08X4L [Monitor][HC] S004 read-only X4 additional causal window, turns 11–14. Match both release precondition receipts and pose_without_support actually delivered before ordinary carry. No physical replay.

I01-R08E2V [Monitor][HC] -m rua_r08m.subset 511869cb8c7c4262bc4fc5269d4ae53a POST2 E2. Read-only original E2 and service reconciliation on laptop. No model or physical replay.

M01-R08E2F [Monitor][HC] Read original E2 solver samples using rua_r08m.effects, no new motion.

M01-R08A6 [Monitor][HC] -m rua_r08m.preflight_review original E2. Archived measured gap vs planned samples, actual reference and recorded joints, scratch geometry only. No step, request or new authorization.
I01-R08X5 [Monitor][HC] -m rua_r08m.prefix 95ba06c5:simulation/rua_r08/prefix2691.json. Recount published same-pose paired predictions, no claim to have original S005 observations yet.
M01-R08A6B [Monitor][HC] Same offline A6 inputs after JSON would not encode numpy.int64 length. Keep initial exit, change count serialization only.

M02-R08B1 [Monitor][HC] Local isolated -m rua_r08m.predict_test E2-run. New read-side default OpenArm body-only dynamics using measured joints at t0, motor reference and registered target with NO movable objects. Compare planned and predicted palm against original RGB-D excluding projected self. Validate against aligned samples, report exclusions/limits. No dispatch, no live model, no repeat of E2 world, no contact authority or historic score change.
M02-R08B2 [Monitor][HC] Same reference as B1, correct joint-state named measurement decoding before forecast (B1 exit1 before simulation), check velocities too. Use native binding cutoff for body silhouette.

M02-R08B3 [Monitor][HC] Same simulation-only open-loop diagnostic and priors as B2. Replace ray-vs-raster mismatch with self-only native silhouette at each calibrated exposure and exact branch-and-bound ordering. Test adverse self return, compare coverage, cost and sampled response. No live action.

M02-R08B4 [Monitor][HC] Compare time-block valid support bounds to B3 archive and analytic brute-force controls (7 transformations, including empty). Same E2 original start. All path samples, no physical dispatch, no model or change to safety.

M02-R08B5 [Monitor][HC] Fresh isolated measurement control, -m rua_r08m.wire_control E2-run. Check shipped same start depth, schema, tool/dispatch freedom, lookahead query vs original, joint target and motion away, stale and bad references. No write, no inference, no resumption.

M05-R08E3 [Monitor][HC] Matched E2 layout, protected ContactClock, goals and tools, with observed_motion on the native check_motion response only. New policy instance, ordinary greedy Qwen3.5-4B 851bf6e8, same D1 gate. No model cue, prescribed check/act, answer, dispatch on behalf or follow-up without valid transition. Compare same action only if spontaneously asked; preserve the earliest observed divergence. Laptop isolated_job.py -m rua_r08m.observed_motion R05M-M05-R08E3 --vlm-port 19165 --semantic-port 19166 --deployment-file <M05-R08SITE3>/deployment.json --request-journal <M05-R08E3>/requests. Detached authorized S47 GPU0 and SAM23 GPU2, SSH39/40, POST3. No repeat-runs or old unknown resumption. Score and safety identical to E1.

I01-R08A7 [Monitor][HC] -m rua_r08m.landings local raw A2..5 all six originals, no simulation or model. Compare full original block0 solver prefix, same goals/rights, all adverse cases and real table transfer. M01-R08ACOPY dedicated second copy, authorized school experiments-lite/R05M-M01-R08ACOPY via rsync --files-from and verify hashes. Do not modify originals.

M02-R08C1 [Monitor][HC] Offline -m rua_r08m.change_controls A5 on laptop. Two actual cameras before approach, native alignment, post lift. Check earlier surface projection vs independent scalar convention, unchanging, view loss, absent depth, misbound, late, halted and unknown. No new frames, inference or motion. Preserve native guard, no truth delivered.

M03-R08C2 [Monitor][HC] Laptop isolated -m rua_r08m.change_bench fresh native/developer controls Predicted (original on-demand), Reader (concurrent), AfterReturn (serial) exactly once each. New neighbor (0.034,0.084,.32), destination (.225,-.106), original geometry, A4 prior same-index fallback on pre-write exhaustion only. Unchanged sensors including internal and same optional terminal snapshot. Compare original q/ctrl/contacts and real elapsed vs actual overlap, history arrival, pickup and release, no claim of policy utility. Separate legitimate worlds. Preserve every failure. No inference or new authority.

I01-R08C3 [Monitor][HC] Laptop -m rua_r08m.change_review M03-R08C2 original worlds. Reconstruct measurements and compare on-wire opportunity, all calls, exposure IDs, timing, ctrl, physics and contacts. No policy/physics or replay. M03-R08CCOPY independent second copy to existing school experiments-lite/R05M-M03-R08CCOPY and full SHA checks.

I01-R08E3V M01-R08E3F [Monitor][HC] Local receipt verification and original solver readback after terminal only. -m rua_r08m.subset run POST3 E3 and -m rua_r08m.effects run. No action, no inference, no resumption, independent physical intent assessment.

M02-R08B6 [Monitor][HC] Local -m rua_r08m.reference_check M03-R08C2. Same observed source linked through the original call/response and new requested views after lift and withdrawal, also point evidence, wrong source/run/order/binding/unknown. Check tool parity and original action surface. Saved observations only, no decisions, no motion, no inference.

M05-R08E4 [Monitor][HC] Matched E3 paired OpenArm layout, exact user goals, implementation, rights and scoring except b5fe5fb5 reference measurements on requested snapshots. Do not change behavior on absent evidence, give no preset coordinates, designated tools or action sequence. Measure acquisition, delivery vs use, actual movement and stability vs intent, self-report, other object, transfer and total cost. Treat trajectories as independent after first action divergence. New isolated fresh instance once, no retry. Detached laptop -m rua_r08m.reference R05M-M05-R08E4 --vlm-port 19167 --semantic-port 19168 --deployment-file <M05-R08SITE4>/deployment.json --request-journal <M05-R08E4>/requests. School authorized V100S 3 S48 19043 (same Qwen3.5-4B 851bf6e8 ordinary low greedy D1), 1 SAM24 19041 (same native SAM3 on demand), SSH41/42 and POST4 dedicated. No resources shared with E3, no new model, no real hardware. Keep old guard, unknown isolation and full evidence.

M01-R08A8 [Monitor][HC] Local original E3 first-goal completed prefix read only. -m rua_r08m.request_geometry E3-run 22. Two actor TCP submissions, exact FK chain limit vs local IK and all distinct earlier measured start poses. No planning permission, no dynamics or new inference, no influence on the same actor.

M01-R08A9 [Monitor][HC] Same E3 first-goal read-only test as A8. Use the delivered nested execution_guard_state.body_measurement.joint_state rather than outer axes-only measurement. A8 KeyError before solve retained. No new inference, dispatch or physical steps.

M01-R08A10 [Monitor][HC] -m rua_r08m.ik_contrast A9/geometry.json laptop. Fixed two recorded pose requests and same cartesian.py 24-seed family. Native dogbox, SciPy trust-region reflective and position-only contrast, same control acceptance residual. Position-only changes intent, never substitute. No actor, no integration or score/limits changed, finite diagnostic search cannot prove global infeasibility.

M01-R08A11 [Monitor][HC] Laptop static -m rua_r08m.family_check E3 27. Only original measured and actor-selected patches, current compiled seven-axis chain and fixed nominal surface-normal pick family. Include weighted IK residual in reach bound, continuous yaw lower bound and full-circle checks. Positive controls from same original actor. No physical steps, model inference, identity or goal access, no new runtime gate. Test the task design before attributing misses.

I01-R08SIDE [Monitor][HC] laptop to existing school experiments-lite/R05M-I01-R08SIDE. Verify raw M01-R08A2..A5 and M03-R08C2 external study/{registration,calls,effects}.json bytes against previously archived min / comparison tarballs, write immutable separate per-member SHA lists and copy only the original study sidecars to a new directory. No recomputation, no overwrites, no experiment.

I01-R08X6 [Monitor][HC] local offline -m rua_r08m.motion_inventory /dev/shm/evorua-r08-eval. S005 T001A T002 actual 719a5322 motion tarballs and original lists. Independently verify archived byte coverage and extract new read-only raw material to temporary RAM analysis area. No model, physical action or replay.

I01-R08X7 [Monitor][HC] Local detached -m rua_r08m.panda_motion /dev/shm/evorua-r08-eval, fixed 719a5322 X6 originals. Check every selected control, receipt, solver scan, physical outcome and cost ledger. Reconstruct joint/TCP branches from exact numeric MJCF arm subtree, no external mesh imports, no physical execution, model or replay. Distinguish engineering censor and unknown cost.

I01-R08X8 [Monitor][HC] Local isolated -m rua_r08m.panda_branches /dev/shm/evorua-r08-eval on X6 verified S005. Check actual post-step joints vs plans, accepted samples and solve every first omitted point and paired endpoints. Distinct goals, states and compatibility must remain separate. No physical integration, collision audit or model. Bounds inherited verbatim.

I01-R08X9 [Monitor][HC] X8 wrote all 399 verified rows but failed serializing the NumPy integer in grouped counts. Rebuild summary from those rows only, no new solve, model or physics. Keep X8 exit and original branch file.

M01-R08A12 [Monitor][HC] Laptop isolated -m rua_r08m.west_control. Developer positive control, not actor: E3 change only second XY to R06 TWO4 separation, same two measurements, contact-clock, original goals and protection. Once, sequentially on one fresh body, no reset. Test original R06 two reference destinations in developer-only file, check then attempt if valid, up to two native preview batches on each, one actual dispatch only per valid operation. Check factual transfer, placement, retreat, and isolation of non-target. Keep failures; no actor sees references or scores. No model or new authority.

M01-R08A13 M01-R08A14 [Monitor][HC] Laptop, -m rua_r08m.windows runs/b2017d59c13f4c50baa3f3a6a67f5731 then M01-R08A14 detached archive of A12 raw, study and A13 readout to the authorized school experiments-lite/R05M-M01-R08A14 (new namespace, member SHA256). Separate first and second handoff, support, non-target preservation and preceding table footprints, no new action, binary criterion or model.

M01-R08E3W M01-R08E4W M01-R08E4F I01-R08E4V [Monitor][HC] Local after closed original: -m rua_r08m.windows <E3|E4-run>, -m rua_r08m.effects <E4-run>, -m rua_r08m.subset <E4-run> <POST4> <E4-job>. Include zero-advance instruction windows and sample lag. E4 same unmodified evidence scope as E3. Preserve unknowns, no physical or model replay.

M03-R08DISK1 M03-R08ORPHAN3 M05-R08REC3 M05-R08REC4 M05-R08COPY3 M05-R08COPY4 [Monitor][HC] Operations incident. A partial-clone object-size query triggered Git auto-packing at low free space. Both actors exited on ENOSPC. Local original frozen actor starts, logs, journal fragments and empty exit files retained. No actor resumed. Actual runtime registrations in each job's request. After exact identity and birth verification orphan terminal client S47 sole owned unfinished worker explicitly cancelled. S48 served final proposal did not establish delivery. REC3/4 basename error kept. COPY3/4 read-only surviving byte replication and SHA verification completed. Sparse duplicate-only disk recovery, all original runs preserved.

M03-R08BILL1 [Monitor][HC] Detached local -m rua_r08m.receipts JOBS E1_RUN E2_RUN E3_RUN E4_RUN, authentic POST1/2 and COPY3/4. Resolve identity, receipts, charges, orphan, time and GPU peaks only from complete lines. Preserve missing exit/history/files as missing. No replay, model or physical advance.

M01-R08A15 [Monitor][HC] Laptop detached -m rua_r08m.scope_check. Independent shadow test, first two no-motion batches of A12, and a geometrically excluded original E3 blue point. Compare seeds, failure and option fields, gray-zone recovery, clocks, native tool exposure, stale/foreign/no record negatives, no operation or model. Original arm warmup and rendering only.

I01-R08X10 [Monitor][HC] Independent frozen 0159e656 S006/S007, T003/T004 packages at temporary RAM root. Verify every included member, raw motion and actual event tables. No inference, action or replay.

M05-R08SITE5 M05-R08E5 M05-R08POST5 [Monitor][HC] Fresh independent single OpenArm body (west layout same as A12, no fixture sequence or actor access to that study), two successive original E1 user instructions. Historical recovery controls, same actor-chosen reference and check_motion forecast from E4. Laptop isolated -m rua_r08m.west R05M-M05-R08E5 --vlm-port 19169 --semantic-port 19170 --deployment-file <M05-R08SITE5>/deployment.json --request-journal <M05-R08E5>/requests. Authorized school GPU0 S49 19040 existing 851bf6e8 Qwen3.5-4B ordinary gate/low, GPU2 SAM25 19042 native SAM3 on demand, SSH43/44. Freeze before single deployment. Original task, policy, tool rights, guards, score and unknown isolation maintained. Observe request, alternatives, actual adjustment, transport, change of spot, support, retreat, side effects and reporting per instruction, include failures/cost/no dispatch. No terminal continuation, no retries, no caps or required search.

M05-R08SITE6 M05-R08E6 M05-R08POST6 [Monitor][HC] Paired new independent E5 scene/first input and all preexisting authority, scoring and two original goals. Only opt-in read-side difference is 1d2a4670 local_search reply on agent-selected exhausted compound search. No action or hint. Compare pre-exposure input, first post-evidence decision, actual recovery, effects, earlier success preservation, time, observation/usage costs; separate prior divergence from treatment. Laptop isolated -m rua_r08m.scope R05M-M05-R08E6 --vlm-port 19171 --semantic-port 19172 --deployment-file <M05-R08SITE6>/deployment.json --request-journal <M05-R08E6>/requests. Authorized GPU3 S50 19043 same revision/config, GPU1 SAM26 19041, SSH45/46. One fresh instance. Same bounds as E5. Archive actual service/client histories, sample support and contact durations. Monitor disk/worker progress; no service restart or resubmission.

M01-R08E5W M01-R08E6W M01-R08E5F M01-R08E6F I01-R08E5V I01-R08E6V M03-R08BILL2 [Monitor][HC] Detached original run readback after terminal, -m rua_r08m.windows <run>, rua_r08m.effects <run>, rua_r08m.subset <run> <POST> <job> and rua_r08m.receipts JOBS - - - - <E5> <E6>. Preserve incomplete windows, no reinterpretation of unknown or supervision. Never rerun a model or physical trial in audit.

M01-R08PREFIX1 [Monitor][HC] Laptop isolated -m rua_r08m.incident JOBS E3_RUN E4_RUN after storage interruption. Actual recorded successful request pairs only, solver/sweep complete lines through ENOSPC, mark missing trailers/missing poses. Compare observed contact hulls in support plane separately from full footprint, ages, direction and unknowns. Preserve zero-byte response files and exact selected raw slices for cross-review. No recovery by replay, no new inference.

M01-R08PREFIX2 [Monitor][HC] Read-only PREFIX1 successor. First reader assumed all nested metadata had command times, KeyError retained. Absent nested time is null, no inference of clock from other actions. Same original inputs, no motion/model.

I01-R08X11 I01-R08X12 [Monitor][HC] Local detached read-only -m rua_r08m.matrix_inventory TMP/R08S011 TMP/R08T005 TMP/R08T006 and separately S006 to S010. Fixed 655b1135, check source members, exact three supplemental trace hashes and event/control ledger metadata. No physical control, model or resumption.

I01-R08X13 [Monitor][HC] Isolated local -m rua_r08m.west_review /dev/shm/evorua-r08-eval, frozen 655b1135. Check S011/T005/T006 three original input/state hashes up to first different command; complete solver and contact continuity through first error, handoff, unknown isolation, support and release/withdrawal. Separate proposals, authorizations, costs and opportunities. No replication or new inference.

I01-R08X14 [Monitor][HC] -m rua_r08m.west_delta /dev/shm/evorua-r08-eval R08S011 R08T005 R08T006. Compare each committed input vector at and before release. Verify actual offered fields, second task exposure and proposals independently from isolated execution. No simulator use, model or resumption.

I01-R08X15 [Monitor][HC] Local detached -m rua_r08m.signal_review TMP/R08S006 ... TMP/R08S010, known 655b1135 original archives verified in X10/X12. Sample-to-input-to-action clocks, all gallery tiles, wrist projective support, release and sensor responses. Record visibility and dispatch separately, including interrupted segments and camera counterexamples. No inference, control or simulation.

I01-R08X16 I01-R08X17 [Monitor][HC] Close pending read-only review of existing 655b1135 originals. Local isolated -m rua_r08m.close_review timeline TMP/R08S006 and separately reverse TMP. Preserve failed X15 and raw wall-clock inversions, test command and audit proofs independently. T003/004 compare S005 actual pre-divergence traces, step 161 FK and commanded vs achieved endpoint, both objects after divergence. No physical integration, model, permission or score change.

I01-R08X18 [Monitor][HC] Detached -m rua_r08m.signal_review TMP/R08S006. X16 exposed X15 reader indexing neighbouring actions at #91 step 298. Attribute no input timestamps only if strict zero steps/scans, empty exposure and successful receipt, preserve decision, command, endpoint, proof and time ordering; unchanged checks for all actual controls. No execution or success reinterpretation.

I01-R08E56INPUT [Monitor][HC] Existing E5/E6 post-exit accounting only, laptop -m rua_r08m.west_inputs JOBS E5_RUN E6_RUN. Reconcile first wire, input IDs, model content, tool order, actual selected feedback and dual RGB in next wire. Distinguish replies from adoption and partial from completed operations. No actor, inference or integration.

M03-R08F01 [Monitor][HC] R08-F F03 developer comparison, isolated laptop -m rua_r08m.foundation.probe E5_RUN JOBS/M01-R08A12. Compare original 9 yaw + relative endpoints with installed KDL 1.5.1 full 7R seeded at actual joints and Sobol 16 (seed 3, diagnostic coverage only). Recheck via MuJoCo FK and original joint/pose bounds. Test OMPL 1.7 RRTConnect with original 2 s hybrid planning budget on first eligible pair vs existing full guard. Exact archived joints at each request, neighbouring latch samples separate approximations for sweeps. No controller writes, model, replay of unknown, tolerance change or global impossibility claim. Observe A12 positives, E5 IK/collision negatives, cost and approximations. Raw artifacts under R05M-jobs/<id> and frozen source in request. Common runtime.py imported unchanged from Scientist 2c69da0c, blob 96765f1e, not a second implementation.

M03-R08F02 M03-R08F03 [Monitor][HC] F03 fresh developer simulation witnesses only, laptop -m rua_r08m.foundation.witness E5_RUN 9 then independently 11. Same named scene, original validated E5 measured operations 1–8 only in new bodies with new IDs, compare every archived trace row and end joints, no model or unresolved requests. Verify legacy relative target still rejected then offer explicit non-straight endpoint planning with installed OMPL + PathSimplifier, same Planner.check, motion10 loaded constraints in planner, same independent motor tracking, contact, collision, payload checks. Only actual execute_pose advances. New run IDs stored in origin.json. No implicit new action or human success label. Stop on mismatch or unknown.

M03-R08F04 监工本机隔离只读，foundation.transfer E5 M03-R08F02 M03-R08F03 对照两条名义拒绝与新试次全段物效及逐件哈希，原评分保护不变，无新物理或模型。

M03-R08F05 监工笔记本既有授权学校二副本，R08F-verified-copy.sh 91187c29c4a6dee2f31faecf2fb46a49febb34e989ce00e46ce4ddd21937d3bc 全成员 SHA，原 F02、03，不含其它数据或凭据。

M01-R08F06 监工新隔离仿真实例，foundation.controls E5 E6 live。原 E5 第一条已知空载运动，新身份，合成协议及真实注册、微分、读图与取消负控，不连模型、不重发 E6。

M01-R08F07 M01-R08F08 M01-R08F09 监工本机新身份真积分单动作，合成协议 controls E5 E6 live/serial/unknown。保留 F06 失败。修 evidence_id 关键字，原活动窗口与 timing04 的 1.2s 记录窗分开。零模型。

M05-R08SITE7 M03-S51 M01-SAM27 SSH47 SSH48 M05-R08E7 M05-R08POST7 [Monitor] R08-F 首条完整自主对照。固定代码用本提交，笔记本独立隔离实例 foundation.pilot 沿 E5 同场景、同首任务与自然终答后相同次任务。原有学校 4B (GPU0) 及可选 SAM3 (GPU2)，用户单元与服务器 tmux+原守卫。首段实际运动中点取真实双目/单滑块/FK，Open-RUA 调度同 4B 全工具未承诺候选，回执及返回时双图优先，后续主决定自由取舍。无旧调用重发，无动作、时长、Token 硬限。对照 E5 已知成本与分段物效，另核早、迟、弃用成本以及缺失。按 R08-launch.sh 7 foundation.pilot 固定工作树与端口、原有请求和服务归档，不改保护，不补发，异常保留。

M03-R08F10 监工 E7 已交付#4的只读运动试算反例。新隔离实例核同起点命令在查询与执行边界，正、负、历史输入与保留实际派发保护；仅初始稳定，不给模型任务决策，不更动 E7 冻结试次。

M05-R08REC7 监工本机 E7 手动结束同参只读误拒循环，按原客户端、双端 wire、完整回执、取消身份、成本及物理日志核对。POST7 缺末响应退出1保留，新 ID 不再推理。 M05-R08END7 按原 END34 身份、实际进程及空闲回收，限 S51/SAM27/SSH47–48。

M05-R08SITE8 M03-S52 M01-SAM28 SSH49 SSH50 M05-R08E8 M05-R08POST8 [Monitor] 新隔离双目标，R08-launch.sh 8 foundation.pilot，固定本提交。沿 E7 除纯几何查询外相同入口，原工单与任务、学校原4B普通GPU0及SAM3 GPU2；核对全成本、真实状态和未发提案，异常保留。无旧响应复用、无未知重发、无额外步时限制。

M02-R08F11 监工本机只读 E5/E6 全部在档双目公开 RGB-D、单侧滑块和 FK。用空场已知手指网格与 URDF mimic 约束试算可见量，原解算力与接触只作独立比较，核持有、空夹、撤手反例，不派发。

M05-R08END8 [Monitor] E8 原始最后一次完整生成、格式拒绝与交付独立对账。独立本地托管；SHA、双服务身份与原请求逐一验证、确认为闲置后仅释放原 S52/SAM28 与 SSH49/50。无新模型/运动，不恢复试次。

M02-R08F12 M01-R08F13 [Monitor] 监工本地隔离。F12 只读 E5/E6 撮合可见点及指内平面间距，F13 用 E5 首运动与合成协议固定对照，比较接入只读几何统计、滑块时间窗、RGB-D 完整性后是否仍逐样本相等。无模型，原控制保护。

M01-R08F14 [Monitor] 原始 E8 完整 EOS 格式拒绝、回执身份与 16 种错包及锁定/未知负控。只读本地，不计算表达式，不补发旧请求。

M01-R08F15 [Monitor] 隔离、合成协议、无推理。以 E5 首动作固定初/中/后，原始三场景 steady/pulse/unrelated，0.60–1.075 仿真秒材料变色，用同刻 RGB 差分、双层送达、物理前缀与写入权检查。非自主成绩。

M01-R08F16 [Monitor] 只读 F15 三条已落盘结果。保留 PNG 严格相等反例，逐通道最大差、超过一个编码级的像素数及物理同一性另列，不改成绩，不重跑。

M05-R08SITE9 M03-S53 M01-SAM29 SSH51 SSH52 M05-R08E9 M05-R08POST9 [Monitor] R08F-launch.sh 9 foundation.indicator <本提交> --case pulse --feedback visual，独立持久、同一 4B 无思考/V100S 0、原 SAM3 V100S 2 可选。以 indicator.TASK 同一空手目标、E5 布局，材料变化按仿真时钟独立于选择，实际观察/回复/修订/真实 ΔY 与 ΔZ/原物保持分别核算。首动作和动作数均不限；无运动、漏看、动作未知、未改向、迟到均保留，不替模型修正、不重放。三个实例顺序独立对账，后继须先核无在途及资源。

M05-R08SITE10 M03-S54 M01-SAM30 SSH53 SSH54 M05-R08E10 M05-R08POST10 [Monitor] R08F-launch.sh 10 foundation.indicator <本提交> --case steady --feedback visual，独立持久、同一 4B 无思考/V100S 0、原 SAM3 V100S 2 可选。以 indicator.TASK 同一空手目标、E5 布局，材料变化按仿真时钟独立于选择，实际观察/回复/修订/真实 ΔY 与 ΔZ/原物保持分别核算。首动作和动作数均不限；无运动、漏看、动作未知、未改向、迟到均保留，不替模型修正、不重放。三个实例顺序独立对账，后继须先核无在途及资源。

M05-R08SITE11 M03-S55 M01-SAM31 SSH55 SSH56 M05-R08E11 M05-R08POST11 [Monitor] R08F-launch.sh 11 foundation.indicator <本提交> --case unrelated --feedback visual，独立持久、同一 4B 无思考/V100S 0、原 SAM3 V100S 2 可选。以 indicator.TASK 同一空手目标、E5 布局，材料变化按仿真时钟独立于选择，实际观察/回复/修订/真实 ΔY 与 ΔZ/原物保持分别核算。首动作和动作数均不限；无运动、漏看、动作未知、未改向、迟到均保留，不替模型修正、不重放。三个实例顺序独立对账，后继须先核无在途及资源。

M05-R08F17 M05-R08COPYF [Monitor] F17 原样对接科学家 d76881f7 的 rua_r08f.__main__ 运行 inspect，本机导入与协议、无推理。COPYF 只读 F13 与 F15 三份合成对照全原件新建原授权学校私库二副本逐 SHA 核验。

M05-R08F18 M05-R08COPYF2 [Monitor] F17 在 Panda 入口按 cwd 读历史视角，文件不在此相对路径。F18 按 R07 已核原 R05M-sources/R01/a0/views.json b558e854 作为 cwd，原样 inspect，不替换内容。COPYF 原调用把 bash 当 Python 文件，退出 1 未传输；新 ID 经核 SHA 后 execv bash，原四份摄像检查文件。

M02-R08F19 [Monitor] 原 A4 两版、A5、A12、E5 全下放时段，纯事后对账。闭爪末的 FK 到已标桌面法向距离作为无力传感器候选几何参照，对比求解器独立真值。无需新动作，不用历史真值给控制器。

M05-R08REC9 M05-R08END9 [Monitor] E9 运动2已完成后反复同一时刻读取，双机深度逐像素不变，RGB最大差1档，末4条完整文本完全相同。监工人工停止单项在途 23c6c9fb6c564533a10bccfad6cdfabe，保留未自主终答和未知，不重发。对账所有完整请求与末条取消，核对自有身份及空闲后释放 S53/SAM29、SSH51/52。

M05-R08F20 [Monitor] 只读 E9 原图、主请求、侧读、两端事件、实测手臂和场景逐步对账。只比较同一主机单调时钟，取消部分不推测成本或选择。

M05-R08LINK10 [Monitor] 原 SITE10 在断连前已退出 0；E10 客户端未创建，SSH53/54 失联。18:04 北京先对旧原件哈希、S54/SAM30 双端出生身份与零请求，全部相同时只恢复原两条转发，严格沿用 8c255036 E10 登记与原资源，不恢复未知。

M02-R08F21 M02-R08F22 [Monitor] 新实例本机独立隔离几何候选，按既有开发者 A4 shift、A12 west 连续目标，plane_control shift/west。闭合末已测 FK 相同支撑高度，原关节控制和保护，去除接触调钟，检查承载、下放、释放、后撤及物效。保留首次拒绝或触发，不按终态改写保护或成绩。零模型，不是真机。

M02-R08F23 M02-R08F24 [Monitor] 同 F21/22 两个既有隔离开发者布局只增加 Ruckig 0.9.2 单标量时间律于 lower，沿原已扫掠线段与公共控制，速度/加速度不高于原参考解析上界，比较体间侵入、支撑转换、撤离、成本与副作用。无模型或真机。

M02-R08F25 M05-R08COPYG [Monitor] 只读同布局八个实例首下放前逐样本对齐、下放/释放/撤离和保持定量对账，原 F21–24 四份原始实例同目录私有异机逐文件 SHA 核验。

M05-R08F26 M05-R08F27 [Monitor] E10 steady 与 E11 unrelated 各只读原档，按 F20 原调度与物效核算。原有口径、已确认前缀与未知隔离，不以方向误差的符号认定到达。

M01-R08F28 M01-R08F29 M01-R08F30 M01-R08F31 M01-R08F32 [Monitor] 本机隔离 stream_check 对照，E5 首个已确认指令，合成协议，不连接任何模型。顺次 encoder visual、encoder unknown、steady visual、pulse visual、unrelated visual。只换读侧按 Live 原 0.25 仿真秒时钟，核峰值历史索引、全量回看、实际原件、信息机会和物理同前缀，encoder 同用 F23–24 候选身体，原版保留。

M05-R08COPYH [Monitor] 按 F28–32 五个新实例原件用现有私有脚本二副本逐 SHA，保留原 E5、E6。
M05-R08SITE12 M03-S56 M01-SAM32 SSH57 SSH58 M05-R08E12 M05-R08POST12 [Monitor] 原部署 4B/SAM3 GPU0/2，隔离 OpenArm 本机 foundation.indicator --case pulse --feedback visual --stream，沿 E9–11 原英文任务与光学窗、布局、保护和自主选择，不催动作，不改变视觉可达性。同任务新实例，关注真正取证机会、独立决策、真实轨迹、终答、交付时序及所有成本。连续相机、历史投影、位移、上下文共同候选，不归因单因素。无模型步数硬限，异常按原身份核查、隔离、未知不重发，终态逐 SHA 备份和自有回收。
M05-R08SITE13 M03-S57 M01-SAM33 SSH59 SSH60 M05-R08E13 M05-R08POST13 [Monitor] 原部署 4B/SAM3 GPU0/2，隔离 OpenArm 本机 foundation.indicator --case steady --feedback visual --stream，沿 E9–11 原英文任务与光学窗、布局、保护和自主选择，不催动作，不改变视觉可达性。同任务新实例，关注真正取证机会、独立决策、真实轨迹、终答、交付时序及所有成本。连续相机、历史投影、位移、上下文共同候选，不归因单因素。无模型步数硬限，异常按原身份核查、隔离、未知不重发，终态逐 SHA 备份和自有回收。
M05-R08SITE14 M03-S58 M01-SAM34 SSH61 SSH62 M05-R08E14 M05-R08POST14 [Monitor] 原部署 4B/SAM3 GPU0/2，隔离 OpenArm 本机 foundation.indicator --case unrelated --feedback visual --stream，沿 E9–11 原英文任务与光学窗、布局、保护和自主选择，不催动作，不改变视觉可达性。同任务新实例，关注真正取证机会、独立决策、真实轨迹、终答、交付时序及所有成本。连续相机、历史投影、位移、上下文共同候选，不归因单因素。无模型步数硬限，异常按原身份核查、隔离、未知不重发，终态逐 SHA 备份和自有回收。
M05-R08F33 M05-R08F34 M05-R08F35 [Monitor] 顺次只读 E12 E13 E14 原档，按 F20 基准核算及补充 D415 连续曝光检查。
