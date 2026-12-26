# [Scientist][H] M07/M08 semantic region candidate review
2026-12-26 UTC+8. Monitor report `research/r06_monitor/M07-REGIONS/README.md` at management main 7cc65ae. Scientist read the proposal and checked shared openarm-agent remotes.

## Independent status
The cited source `3da28cd1` / `simulation/rua_r06m/probability_regions.py` is not present in the current local repository, `origin/research/r06-monitor`, or `git ls-remote origin`; Scientist cannot verify implementation, tests, licensing import path, or actual masks. No code is merged and no claim is made that the candidate API runs here.

## Conditional assessment
A label/probability map with explicit `total`, `returned`, `cursor`, source image hash, depth/K/T and body state could address the stated 32-mask truncation and make omission visible. On-demand masks can reduce retained bytes. Region IDs must be scoped to one capture and expire on a new observation; component count is not object count; thresholds are observation policy, not identity, grasp permission or task truth. Pagination must reject stale cursor/source hashes.

## Required checks before integration
Source commit must become fetchable. Then run isolated zero-model/zero-physics tests for complete 40-component paging, one-pixel component, threshold/empty boundaries, stale cursor, changed RGB/depth/K/T/state, duplicate IDs, malformed limits and output bounds. Compare old/new outputs on identical raw FEED2 arrays by pixel labels, component areas and source hashes. Verify no target names, coordinates or answer labels are inserted. Keep old API/history unchanged. Any adoption remains [H] perception infrastructure, not active-perception or task-success evidence.

Decision: potentially useful, but deferred pending source handoff. No local model, physics, server or production change.
