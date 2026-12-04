# Supported-cancel attempt 01: no goal sent

## Actual run

The user requested the next step after entry implementation. The dedicated
entry was invoked with the supported-cancel execution and support-confirmed
flags. Evidence: `logs/20261020_supported_cancel_physical_01.jsonl`.

The eleven-second baseline passed its supported-handoff review. Final
preflight failed before send_requested. The log contains no send_requested,
owned_goal, cancel_reply or terminal event. No trajectory or cancellation was
sent, and no motor/controller parameter or reference was changed. The program
exited3 with operator_support_required, not a successful stop claim. Existing
hardware holding remains active. No automatic or manual physical retry was
performed in this batch.

## Identified software defect

The entry collected1117 baseline samples at approximately device rate, then
performed repeated FK and compensation comparisons synchronously on the ROS
callback thread. Offline timing reproduced0.5875s of blocking. The recorded
last sample boundary had a0.49257s source gap and0.58499s host gap. This
violated the unchanged0.25s feedback continuity gate. This is an entry timing
defect, not evidence of a new mechanical failure or missing motor response.

## Minimal offline repair

- `stage_a_preflight.review`: compute FK once per exactly identical joint
  vector, then map results back to every original sample. No sample is dropped,
  rounded or merged for timestamp/extrema checks. FK assumes the fixed model
  is deterministic; no geometry was changed.
- `supported_cancel.review_supported_start`: batch equivalent gain/integral/
  MIT-reference comparisons instead of thousands of tiny NumPy operations.
  All original values, finite checks and tolerances remain checked.
- Entry logs the final preflight verdict and observed active-goal count before
  refusing, so subsequent refusal does not need inference from generic errors.
- A temporary20Hz sampling change was evaluated but is NOT the final fix.
  The final code retains all received baseline states and raw records, including
  short excursions. No thread, watchdog or new controller was introduced.

## Verification and limits

137 tests passed in3.64s. Added regression rejects the recorded final boundary
gap, confirms a single-sample TCP excursion is not lost by exact FK reuse,
and confirms duplicate timestamps still fail even when joint values repeat.

Offline replay of the same1117 baseline states after repair takes0.0544s on
this run and remains eligible for the supported-handoff experiment. Replaying
all1118 recorded samples including the real final gap still fails, as required.
Runtime varies; these timings are not a real-time guarantee. Freshness and final
preflight must still reject future scheduling delays rather than relax limits.

The patched code has NOT rerun a physical execution attempt. Cancellation,
post-cancel load support and J4 response remain unvalidated. No success is
claimed for stage A or the original zero-displacement preflight. A subsequent
attempt must start with fresh live preflight and the existing support conditions;
do not reuse these old samples as current robot state or chain later stages.
