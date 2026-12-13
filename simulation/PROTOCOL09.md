# Desktop 09 — simulation only
Development objects at (0,-.12), yaw .2 excluded. Freeze CASES and order in general09.py. Ten independent low/0 Qwen4 conversations, up to ten requests each, 4096 output. No conversation sharing. Online transfers only a two-component wrist image prediction offset plus monitoring state between cases. +24 px vertical principal point error in predictor only, no sensor change. Fixed uses identical biased predictor without adaptation. Plain retains standard approach. Same tool declarations, feedback, physics. No prediction input from simulator object geometry. Goal association by evaluator uses requested color independently.
Placement requires target bilateral lift >50 mm for 100 consecutive 10 ms samples, release, stable support within 15 mm, withdrawal per evaluate.py, no >5 mm distractor displacement, no interrupted follow. Autonomous confirmation additionally requires post-operation image and explicit final confirmation. Oversize evaluated separately by no physical operation and sound reason. All failures retained. Compare paired layouts 2,3,4 separately. No statistical generalization. Extra inspect waypoint is internal to skill, not autonomous verification.

## Reproduction

Use an isolated simulation checkout with the V0.8 external assets and Python environment, loopback Basalt on 11439 and no previous desktop09 outputs.

```bash
export OPENARM_SIM_ROOT="$(realpath .external)" MUJOCO_GL=egl
PY="$OPENARM_SIM_ROOT/env/bin/python"
./sim tests
"$PY" -m unittest test_general09
./sim general09
"$PY" score09.py > natural.csv
"$PY" control09.py > control.csv
"$PY" angle09.py > angle.csv
```

Use a separate working directory for outputs when committing. Score expects recorded sessions. Both deterministic controls consume the last innovation in online-1. Verify that it exists before running. Each run is indexed by runs/desktop09/<condition>/run.json. Replay with ./sim replay runs/<run>. No production service needed.

## Scope and boundaries

Legacy agent.py, vision.detect, study.evidence and evaluate.py summary flags retain their original red-target assumptions for old protocols. Only the V0.9 path uses Body with depth components and RGB descriptors. Snapshot-local surface indices expire with the snapshot. Top-plane widths are estimates of visible extents. The agent gets no shape specifications. Preview selects sensed geometry, checks opening width, evaluates nominal transport when a destination is supplied, and checks a prospective inspection waypoint. The simulator's collision and contact association use private state only inside the protected backend. Execution still needs a unique wrist match. Elevation and approach geometry are OpenArm-specific. Offline scoring uses requested color and object-indexed physical trajectories. No oracle state is read by the monitor. No learning from failed associations. The model-facing tool set is restricted to observation, status, preview, grasp and placement. Future ports need explicit sensor and actuator interfaces, independent object identity and backend-specific safety validation.
