# Isolated RUA perception contracts

This directory contains Monitor-side candidates for R03-D. The modules are
isolated from the Scientist-owned execution and planning entry points.

## Evidence rules

- `Observation` binds RGB-D data to one camera, state, timestamp, frame and
  calibration source. A cropped region does not create a new observation.
- `ObjectMeasurement` records a visible measurement with an explicit object
  identifier supplied by the caller, source, confidence and revision. A
  revision preserves a later or moved state. It does not assert that the
  object is fully visible or held.
- `SelfWorld.measured_relation` returns a same-state measured vector. It does
  not invent semantic relations such as `left_of`, `inside` or `grasped`.
- `SpatialIntent` distinguishes a relative translation from an absolute pose.
  It is a serializable value contract and has no planning or dispatch power.

The candidates require independent review before shared integration. Tests are
offline contract tests. They do not establish camera calibration, semantic
identity, robot accuracy, collision safety or real-world task success.
