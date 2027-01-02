# Upstream provenance

[PyRUA-Lean skydive/stream_parser.py](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/a99f7520256e656236c40364b8a224339b2d0cae/src/pyrualean/skydive/stream_parser.py) © 2026 PyRUA-Lean Contributors. Apache 2.0, original LICENSE and NOTICE included. Git blob 589a60f5eecbb8db7c19ab8612f8ffd8dbbc4924. The standard-library parser is vendored intact. No weights, vendored robot stacks, XR-RUA or perception models included. EvoRUA imports the JSON decoder and Python statement splitter, keeps Basalt's own native tool collector and its original guarded simulator dispatcher. No parser code modified.

## Notebook return semantics, isolated option

[PyRUA-Lean arms.py, lines 418–435](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/264862317e9957ae2f44c859acb7802142692b89/src/pyrualean/arms.py#L418-L435) (Apache-2.0, reviewed local blob 9c7950a8f60015f9ab1d2093475a8dd22f605cba) and the Coder branch fbabc0e341b0aad39cde12dd5c49e34a112846b3 return the value of a trailing expression. Adapted behavior only in the restricted child for the opt-in cell-value comparison. No unrestricted interpreter, file I/O or eval added. Compile an assignment in place of a validated final expression, run once, use only the last nonempty top-level statement, keep existing explicit result/out precedence, JSON data limits, admission and interruption. This value is untrusted and non-authorizing.

## OpenArm notebook UX

Re-read the [pinned harness.py:740](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/a99f7520256e656236c40364b8a224339b2d0cae/src/pyrualean/harness.py#L740) and coder_tools L1039 (file Git blob 31b516f3d0acabbf1c6f35749fb95fbbd5a9c6cd), ArmToolkit.get_tools_spec (arms.py blob 64da6cdd68b02e98907b81bf9c133402bc9847e9), skydive/duplex_runtime.py:_exec_chunk and hooks.py:execute_statement. [Fast-RUA responding](https://github.com/roboterax/Fast-RUA/blob/5c2f02c3d39a2fb89b7c31e9df61e7ded58ababc/harness/prompts/franka/03-responding.md) also foregrounds the Python tool. Adapt the orientation and JSON dispatch in our own words. No new imports from the upstream host, no enforced single tool, max-turn budget, forced finish or IO privileges. The same unmodified PyRUA stream parser and EvoRUA child are used by both bodies.

## Frame difference baseline · 2027-01-01
[PyRUA-Lean frame_diff.py](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/a99f7520256e656236c40364b8a224339b2d0cae/src/pyrualean/skydive/frame_diff.py#L34-L117), upstream Git blob 8e5ef06ce68b77c40297a4c0f0ba0d5211862d4c, © 2026 PyRUA-Lean Contributors. Apache-2.0, same included LICENSE and NOTICE. Extracted FrameDiffResult, _luma_grid, FrameDiffGate, SceneChangeMonitor, scene result, noise estimator, depth grid and imports, without tracker, unchanged algorithm and parameters. Upstream uses the head camera at turn boundaries for stagnation feedback (duplex_runtime.py:2283). Here it runs on archived D415 frames. This is a separate measurement experiment. A change alert makes no claim about significance, contact, identity or command validity.
The RGB-D monitor and dependencies use [L1186–1218](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/a99f7520256e656236c40364b8a224339b2d0cae/src/pyrualean/skydive/frame_diff.py#L1186-L1218) and [L1298–1595](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/a99f7520256e656236c40364b8a224339b2d0cae/src/pyrualean/skydive/frame_diff.py#L1298-L1595). See hooks.py:945 for upstream mid-stride usage. This simulation's archival test exercises both carrying presets without claiming an actor sensor of load, plus a luma-only comparison. It has no privileged mask or object state, does not issue a stop, uses no 3D obstacle prediction and is not a test of upstream safety.

## R08-F F186 · opt-in duplex execution

[PyRUA-Lean Duplex 7dcd985](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/src/pyrualean/skydive/duplex_runtime.py#L1129-L1245) © 2026 PyRUA-Lean Contributors, Apache 2.0. Modified for EvoRUA on 2027-01-01. See included LICENSE and NOTICE. The original producer, queue, completion event, error collection, sentinel and statement consumer are adapted in ../stream.py, ../cell.py and ../arm_cell.py. Original runtime blob 75ec95aaada0f13477dfcf2588938ecabbad3bfd. The same complete unmodified upstream stream_parser.py as above still drives JSON extraction and Python splitting. Kept the reader independent, drained the original Basalt stream, dispatched on the existing owner only and retained prefix receipts on interruption. Moved incremental decoding onto the consumer to share the existing interpreter. No auto-generated identity, post-hoc Python repair, host exec, camera prefetch permissions or robot control from upstream. Source API, local model and OS child are separate dependencies. The standard library reader has no new dependencies.

[StreamRUA 0517c9a](https://github.com/synsis/StreamRUA/blob/0517c9a4a098bd87284d864e812e0c0776baad15/src/streamrua/runtime/brain.py) dispatch checks and epoch invalidation reviewed (MIT, no code copied in F186). Keep current operation validation and physical readback here. Neither the dispatch timestamp nor the first tick stands in for observed displacement.

## Coder intervention · OF189/190

Rechecked Duplex 7dcd985 [ArmToolkit](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/src/pyrualean/arms.py#L165-L184) and [coder_tools](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/src/pyrualean/harness.py#L1039-L1076), Apache-2.0. Adapted the notebook-only exposure (plus free final answer) as an experimental comparison. The workspace method table is generated directly from the current body, including live operation identity, close permissions and feedback options. No host interpreter or implicit success tool. Only the wire presentation differs from the dual menu. The first implementation exported methods before the feedback schema extension and applied the close wrapper to the outer notebook. The equality check caught both before any physical trial. Export after configuration and apply close checks to methods. Compare both the initial and post-operation API to the dual menu in test_early.

## GPT transport · OF205

[PyRUA-Lean openai_runtime.py L152–180](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/src/pyrualean/openai_runtime.py#L152-L180), upstream Git blob e9d1085dcb7808302a261d521de8645d6bf0f943, © 2026 PyRUA-Lean Contributors, Apache-2.0 (LICENSE and NOTICE here). Extracted build_openai_tools_body and its constant/imports unchanged, omitting transports with additional providers, unverified prices, account assumptions and retries. New local glue uses only the previously configured simulation endpoint. Preserve the extra usage packet from the observed service, feed a copy to the existing collector, retain the original SSE separately.

## Steering · F206

[PyRUA-Lean reflex.py, imports and L52–203](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/src/pyrualean/skydive/reflex.py#L52-L203), upstream Git blob 5d416725375b8b929d3c2b639b9e543f89d9ae1a, © 2026 PyRUA-Lean Contributors, Apache-2.0 (LICENSE and NOTICE here). Extracted the event, exception and full thread-safe steering queue unchanged. Omitted robot, camera and telemetry imports, including the optional hardware gate (postponed annotation). The simulation supplies no release gate. Its existing independent checks always run.

Adapt [check_preempt](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/src/pyrualean/skydive/reflex.py#L284-L299) and the [tested interaction](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/tests/test_openai_tools_protocol.py#L363-L464) to the owner and the isolated interpreter. Invalidate pending actions and the old anchor. Keep the original transport and exact full arguments with a separate record of completed vs interrupted work. Draining the SSE keeps final identity, receipts and budget observable. We do not inject a BaseException across the controller or overwrite prior code. Ruckig 0.9.2 (MIT, installed ROS package) velocity mode and the existing local path-coordinate wrapper determine the braking reference. See [velocity solver](https://github.com/pantor/ruckig/blob/7de6b1035e1cad509251b31b3287d10fbcda6baf/include/ruckig/calculator_target.hpp#L259-L285).

## Target tracking · F211

The previous extraction of gates is replaced with [the complete unmodified frame_diff.py](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/src/pyrualean/skydive/frame_diff.py) from 7dcd9856. Git blob 8e5ef06ce68b77c40297a4c0f0ba0d5211862d4c, © 2026 PyRUA-Lean Contributors, Apache-2.0. License and NOTICE in this directory. All seven previously included definitions have identical parsed Python ASTs. Requires NumPy, optionally OpenCV. Upstream [motion](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/tests/test_skydive_duplex.py#L216-L266) and [occlusion](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/tests/test_skydive_duplex.py#L639-L720) tests from blob fbfbfd8c9ee87697d6cb1f9941b9df425953240f use synthetic images. Run both functions with the imported tracker in isolation. Original upstream timing and smooth/jump defaults are baseline observations only. No upstream task scores are assumed. Adapter uses the observed horizontal patch, table-frame D415 calibration and depth. No renderer segmentation mask, contact or body identity supplied to tracker. Disable velocity extrapolation because the tracker clock is real time and the simulation has a separate clock.

## Visual servo · F212

Expanded the previous steering excerpt to [reflex.py from Duplex 7dcd9856](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/src/pyrualean/skydive/reflex.py#L347-L472), Git blob 5d416725375b8b929d3c2b639b9e543f89d9ae1a, together with unmodified telemetry.py f283d8224d0b0a0bcf1534f58b2e92965cec8fe8. © 2026 PyRUA-Lean Contributors, Apache-2.0, LICENSE and NOTICE here. The replaced import was used only by two postponed annotations. Simulation keeps its own guards. The only active visual path is check_visual_servo. Added an optional observation check immediately after tracking and a recheck status that can request a fresh surface even for a false static result. Reacquisition with this adapter uses observed D415 patches, so its telemetry and returned SAM3 provenance flag reflect that. No SAM3 access, ASR, hand-safety replacement, privileged mask or other hardware interface.

## Visibility after a stopped approach · F245

[Whole visibility.py](https://github.com/thodan/bop_toolkit/blob/de5451f78c675ac0aaaf4e9e3852e479aa0963fc/bop_toolkit_lib/visibility.py) unchanged as bop_visibility.py, © 2019 Tomas Hodan, MIT (bop-LICENSE), SHA256 3776fd4e242a09d87403f6d164e2a2faff290c2b2435679e57077f6b854119f9. As in pose_error.vsd and misc.depth_im_to_dist_im_fast, use distances along calibrated rays. Use bop18 and reject missing rays separately. This adapter projects a previously observed rectangle on a measured plane and compares alternate extensions. No meshes, hidden identities or known target poses. No external dataset. Reuse the existing wrist and identity checks before any descent.

F265 · [PyRUA-Lean](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/src/pyrualean/skydive/duplex_runtime.py#L172) Apache 2.0. prefix_digest.py extracts _messages_prefix_digest unchanged with reduced imports. Original LICENSE and NOTICE here match that tree. It guards append-only metadata layout within a stable image/history epoch. It does not bind execution, replace the evidence manifest or authorize speculation. The upstream vision window tests run in the isolated checkout. No images are dropped by this adaptation.

F269 · [IPython 8.32.0](https://github.com/ipython/ipython/blob/56a70e42d5ee6b4871a6e551ab3a22fc7ebe1e19/IPython/core/interactiveshell.py#L3462), BSD 3-Clause, IPython-LICENSE. Adapted last_expr_or_assign in r03c_child.last_binding. Only existing sandbox assignments are eligible. Also display a literal saved key after commit, with no reevaluation and no change to result. No IPython execution environment or extension loading.

## OpenArm vision window

[PyRUA-Lean skydive/kv_window.py](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/7dcd98567ca59ef8e5d5cb9528ac8f8fb71f5bc8/src/pyrualean/skydive/kv_window.py) is unmodified (Git blob 85090c21162fbef3c431ba3b0d0e16aa3aa1696f, Apache-2.0, same LICENSE and NOTICE). The call in skydive/duplex_runtime.py at L1687 and both test_skydive_duplex.py hysteresis tests were examined. The component defaults are 14 and 4 images. The full upstream runtime's 48/16 and 128k profile is larger than the local engine. We use the component defaults and the local engine reserve for the token trigger. Following the chronological grouping of [StreamRUA](https://github.com/synsis/StreamRUA/blob/0517c9a4a098bd87284d864e812e0c0776baad15/src/streamrua/runtime/brain.py#L219) runtime/brain.py at 0517c9a4 L219, the EvoRUA adapter keeps whole D415/D435 sets. It additionally pins the latest snapshot group, last feedback group and explicit review calls, preserves text and exception history, and requires successful byte recovery through the existing read-only methods before replacing a picture with a reference. No upstream model, network or operator authority is imported.

F310 · [Ravens](https://github.com/google-research/ravens/blob/4752ffab487ebd387781ad7890aa540ae2780970/ravens/utils/utils.py#L35-L111), Apache 2.0, © 2024 The Ravens Authors, ravens-LICENSE. Extract get_heightmap, get_pointcloud and transform_pointcloud unchanged, keep only NumPy. Apply the measured cameras of the same exposure in our calibrated tabletop frame. Compare the original [Task.get_random_pose](https://github.com/google-research/ravens/blob/4752ffab487ebd387781ad7890aa540ae2780970/ravens/tasks/task.py#L341) clearance square with the visible extent of a selected top patch. Keep the upstream pixel size. No PyBullet, oracle camera, segmentation, object sizes, pose sampling, policy, or placement authority. Missing rays remain unknown. EvoRUA uses existing body-only sweep results and existing, independent loaded checks.

F335 · [StreamRUA 0517c9a4](https://github.com/synsis/StreamRUA/tree/0517c9a4a098bd87284d864e812e0c0776baad15/src/streamrua/perception), MIT © 2026 StreamRUA Contributors. See streamrua/LICENSE. Direct copies of types.py (85c6c79af5f271c6cb6e64ea11c620baab9ee017) and perception/ring.py (c0297d914ea5f9d54aea1a439248d2fa998e8746), including TargetROIChangeGate and ObservationRing. From perception/scene_table.py (f4a322cf31aca5bbc2136eadd1767773767bdad2) use _dist3 and SceneTableManager, excluding scan_robosuite_sam3, with local imports. Extraction compared by Python AST. No SAM service, external host or other robot's width logic. Both original tests/test_ring_roi.py tests pass with vendored module. Rechecked tests/test_poisoned_oracle.py, test_high_sr_and_perception.py. PIL and Python standard library. Feed matched visible RGB-D tops during actual carry and use the original ROI and scene versions after return. Only a matched element actually remeasured at this frame qualifies. No automatic belief in attached or visible flags, no activation of perceptual interrupts on global changes or a heartbeat.

## PyRUA-Coder live method contracts · 2027-01-02

[PyRUA-Lean Coder prompt.py](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/823ad6a2677b46a0e463583f310e7ceefcb6e271/src/pyrualean/prompt.py#L31-L57)
SHA256 6cc3caf2415cce27311a79eedc840535502c8f0aeeafc51bab9a5a5cd44477f2.
Keep the Apache 2.0 LICENSE and NOTICE already in this folder, checked byte for byte.
In coder_prompt.py retain the annotation and keyword argument formatting helpers.
EvoRUA adapts inspect.Signature to the current JSON Schema tool list, including
runtime-dependent required arguments. No imported interpreter, robot member
alias, dispatch, checkpoint or permissive schema conversion. Verify the full
reverse mapping before use. See method_reference.py and method_study.py.

## Ravens measured free-area proposals · 2027-01-02

Read [Task.get_random_pose](https://github.com/google-research/ravens/blob/4752ffab487ebd387781ad7890aa540ae2780970/ravens/tasks/task.py#L341-L364)
and [sample_distribution](https://github.com/google-research/ravens/blob/4752ffab487ebd387781ad7890aa540ae2780970/ravens/utils/utils.py#L216-L222).
ravens_sampling.py retains pix_to_xyz and uses a private sampling RNG. The
Apache 2.0 license is stored in ravens-LICENSE. level_sample.py adapts mask
erosion to visible level pixels, the existing odd support window and the
calibrated table coordinates. No oracle object mask or action selection.

## In-motion support · F363

[thodan/bop_toolkit de5451f7 misc.py](https://github.com/thodan/bop_toolkit/blob/de5451f78c675ac0aaaf4e9e3852e479aa0963fc/bop_toolkit_lib/misc.py#L93-L107),
SHA256 300f4b65e28a2f487bb0aa7e76689a701dbb340940205ee1051f59c923b68ce0,
MIT, same bop-LICENSE. Extract project_pts unchanged, verified by AST. Reuse
the F245 visibility module with bop18. Compare radial distances on unique
projected pixels of measured D415 RGB-D patches, either stationary or carried
rigidly by the measured TCP. No mesh, class identity, GT pose or command.
