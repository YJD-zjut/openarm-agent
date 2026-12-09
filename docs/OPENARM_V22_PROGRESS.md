# V2.2 implementation and offline evidence

Status: partial implementation, not a commissioned V2.2 release. No robot, gripper, live ROS scene or hardware operation was performed during this development. V2.1 feedback scheduling and JTC handoff are unchanged. Baseline V1 is unchanged.

## Implemented production changes

- `MoveItPlanningPort.refresh_motion_start` and `opening_preparation.opening_stage/run`: after opening, obtain current state and freshly plan the same admitted pregrasp goal using the existing planner and collision checks. Archive the original unexecuted plan/review and replace plan/review hashes. This is replanning, not editing the first trajectory point. The .01 rad actual-start threshold is unchanged. It currently replans after every opening; no measured preparation speed improvement is claimed.
- `grasp_preparation.selected_candidates`: retain an accepted same-frame observed support estimate independently as `carry_support_geometry`, including its revision, metrics and original surface. Rejected estimates are not promoted. Original grasp and visual-align poses remain unchanged.
- Selected candidate look-ahead saves a nominal Lift CSV, digest, endpoint and goal. For an accepted support estimate only, the separate verification-lift goal departs along its observed normal using the original lift distance. This does not change the original grasp target or imply successful attachment.
- `continuation.confirm_attachment`: candidate carry geometry may use the accepted observed support pose. An existing candidate attachment can be updated through the original SceneManager transaction/readback rather than silently retaining the old free pose. Actual TCP transforms and original touch links are retained. Contact candidate is still not grasp confirmation. No global ACM change.
- `continuation.prepare_live` and `HardwareHooks.prepare`: a digest-matching saved nominal Lift reference is reused only with exactly matching measured joint start and the existing endpoint residual conditions. If the start differs, the existing compensated bounded-reference solver updates the path using the saved endpoint as an independently checked hint. No old execution bundle is replayed. Reference time parameterization, command continuity/bounds and physical carried-collision review still run. A nominal CSV is not a ready-to-execute plan.
- `subprocess_adapter`: the existing fallback preparation path receives the same verification-lift semantics.
- No changes to `review_transition`: existing production MCP evidence-based Grasp→Lift admission remains in use, including actual contact receipt, target occupancy and pose applicability. Mock-backed MCP-entry regression tests exercise it.

## Saved real RGB-D replay

Evidence: [support_replay.json](evidence/v22/support_replay.json). Inputs are preserved under `acceptance/fixed52_grasp_20261209_1226/held_d415.json` and runtime preparation `task_e9b6fe78b1834bb1b9823d47f3c3345d/preview.json`. Attachment/corridor inputs are `runtime/preparation/continuation_576afddab57847aeabc4f686fd3d6e64/`.

The visible top polygon and adjacent table ROI were selected manually from the saved image; this is offline evidence, not a new autonomous perception result. The existing depth decoding, surface fitter and support estimator are reused. The historical D415-to-base transform remains independently unverified.

| Measurement | Free/raw | Observed-support candidate |
|---|---:|---:|
| Top fit RMS | 0.9004 mm | 1.4345 mm |
| Box surface RMS | 0.9373 mm | 1.4543 mm |
| Bottom gap to observed plane, preview geometry | -0.3235 mm | approximately 0 mm |
| Center distance to planning table, preview geometry | 19.8794 mm | 19.1359 mm |
| Normal half-extent against planning table | 27.1490 mm | 26.2212 mm |
| Gap to planning table, preview geometry | -7.2697 mm | -7.0853 mm |
| Gap using actual recorded raw attachment versus corrected attachment | -7.8030 mm | -7.0853 mm |
| Same historical rejected joint sample, re-evaluated geometry | -7.9460 mm | -7.2275 mm |
| Full carried collision/path result | historical preparation rejected | NOT VERIFIED |
| Lift preparation elapsed time / reference generation count on real data | not remeasured | not remeasured |

The preview and actual recorded attachment are distinct evidence objects; their raw gaps must not be conflated. Support adjustment translation is 2.1425 mm and rotation 3.2362 degrees. RANSAC-filtered top height is 52.7258 mm; the earlier full-patch calculation was 49.76 mm. These different fits are not presented as identical measurements. All raw estimates remain preserved.

Important: this replay does **not** solve the absolute planning-table registration. The corrected historical rejected sample remains 0.1422 mm below the corrected initial geometry; simply substituting this geometry is not proof that the existing .10 mm corridor condition would accept the path. No support baseline or penetration allowance was changed to hide this result.

## Verification and remaining work

95 targeted tests passed in 5.63 s; a separate candidate-selection run passed 6 tests in 0.44 s (101 total), including the real MCP entry with mocked preparation/execution, stdio discovery, continuation receipts, opening preparation, support collision rejection and actual Python reference-generation routines. New coverage includes attachment transaction repeatability with/without support, exact-start reference reuse, changed-start endpoint-solver regeneration and omission of dense IK for this existing verification branch. Hardware/ROS capture and collision responses in those unit tests are mocked. None establishes real robot success or measured acceleration.

Reproduce:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 integrations/codex_openarm_mcp/.venv/bin/python -m pytest -q \
 tests/test_pose6d_execution_efficiency.py \
 integrations/codex_openarm_mcp/tests/test_continuation.py \
 integrations/codex_openarm_mcp/tests/test_support_departure.py \
 integrations/codex_openarm_mcp/tests/test_attempt_mcp.py \
 integrations/codex_openarm_mcp/tests/test_opening_preparation.py \
 integrations/codex_openarm_mcp/tests/test_continuous_attempt.py \
 integrations/codex_openarm_mcp/tests/test_continuation_review.py \
 integrations/codex_openarm_mcp/tests/test_model_candidate_selection.py
```

`offline/replay_observed_support.py --help` documents saved-file inputs and explicit ROI/polygon arguments. It does not connect to ROS or change scenes. It needs the existing geometry Python environment (including urdf_parser_py).

Still incomplete:

1. Selected-candidate nominal Lift look-ahead validates endpoint/reference generation, **not an isolated carried collision plan**. No complete prevalidated Lift reuse or full failing-trial Lift success is claimed.
2. Absolute observed table versus protected planning-table registration is unresolved. Support-relative fitting alone cannot remove the approximately 7 mm remaining gap. A minimal independent check is the local table plane/height in robot base coordinates and the D415-to-base chain at the saved viewing location; no guessed calibration update is applied.
3. Fresh-state opening planning and support attachment recovery are offline-tested, not hardware-validated. Earlier failed/consumed bundles remain unusable.
4. No new object-motion visual verifier was added. Existing RGB-D confirmation may still return uncertain; robot FK is not object motion.

No new MCP tools, public configuration options, control thresholds, collision permissions or framework were added. Physical timing, gains, feedback100ms rule, hardware limits and approved support allowance are unchanged.

Do not resume motion using this report as authorization. Once the remaining geometry/path evidence is resolved, a fresh operator-confirmed experiment should use the existing observation initialization and OpenArm experiment launcher, a new snapshot/candidate/attempt identity, and the original guarded executor. Current held state must first be reconciled without replaying old bundles.
