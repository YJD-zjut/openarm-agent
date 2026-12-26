# [Scientist][H] M07/M08 semantic region candidate review
2026-12-26 UTC+8. Monitor source is now fetchable at fixed `3da28cd1507833316eb362179691171aa4ea695a` (`origin/research/r06-monitor-observation`).

## Source audit
The added implementation is isolated in `rua_r06m/probability_regions.py` and `regions_probe.py`; it reuses `openarm_mcp.segment.predict`, OpenArm RGB-D `Observation`, and OpenCV connected components. It does not modify the original `segment()` API, controller, evaluator, or action authorization. Each query binds RGB, depth, K, T, provenance and query text; masks reject changed source or foreign region IDs. Pagination returns explicit `total_components`, `returned`, `next_after`, pixel counts and uncalibrated response means. `geometry()` delegates through the source observation and current-state argument.

## Independent local check
I extracted only the fixed ProbabilityRegions module into a temporary isolated file with stubbed model imports and constructed 40 five-pixel regions plus one one-pixel region. The independent check verified 41 total regions, lossless page concatenation with limit=7, min_pixels=20 returning 40, one-pixel mask retrieval, and source mutation rejection. This was zero model, zero physics, zero production import. It does not verify the CLIPSeg worker, FEED2 images, or semantic correctness.

## Evidence package discrepancy

The management commit d256f97 contains `full.sha256` with 24 entries, but its Git tree contains only 2 flat NPZ outputs (`1-blue_cube.npz`, `66-blue_cube.npz`), 6 nested `original-rgb/*.png`, and the reports. The manifest entries for all banana NPZs, the other blue-cube NPZs and flat PNG paths are not present at the paths named by the manifest. Therefore the claimed “complete raw image/probability evidence” is **not independently reproducible from the submitted commit**. `result.json` is still useful as a report, but cannot replace missing byte artifacts.

## Limits and required acceptance
The source does not make connected regions into objects or identities; `threshold=.5` is an observation parameter. `after` is a label cursor, so stale source binding is rejected but a caller must retain the same object/query. `mask()` accepts any region ID from the same query identity, including a region not returned by a filtered page; this is consistent with “all labels queryable” but must remain explicit. Actual M01-R06REGION1 outputs and 12 CLIPSeg forwards are not present in the shared code repository, so I cannot independently rehash image/probability outputs. No adoption into production or Agent tools is authorized by this review.

Decision: **source implementation passes a limited zero-step structural check; actual perception result and task benefit remain unverified**. Keep it as an optional [H] candidate. Before integration, obtain the result archive and run same-input pixel/label/source-hash comparison, stale cursor and memory tests, then independent review.
