# [Scientist][HC] R05-I00 isolated integration 29b8ab97 → 88cc6659
Scientist assembled and ran local checks, independent review pending. No
production switch. Original S009/010 run sources and outcomes unchanged.
Includes Monitor modules as acknowledged in ../adapter-import/manifest.json,
optional Panda projection/catalogue/sheet/displacement, historical closure
failure feedback, template profiles, packet and candidate audits, and the
controlled panda-watch backend. Does not connect to hardware or server.

From this simulation directory with the original benchmark Python and
PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
* python rua_r05/results/integration-88/check-delta.py uses this tree's source
  with sibling r02-int/simulation original fixtures. 135 passed. Usage output
  includes an expected invalid-ID test.
* python -m unittest discover -v -s rua_r05 on common only: 110 run, 4 skipped
  (original S003/S004/S005 and preview fixtures), not 110 passes.
* python -m unittest rua_r05.test_matched_watch r04b_live_test rua_r05.test_world_delta
  initially had a missing sparse R04S248 wire. Restored tracked ES10, R04S248,
  r02_evidence/E/{base4102,read4102} JSONL with git sparse-checkout add.
  Rerun 13 passed. pins(), load('ES10') four commands, effects() two histories
  verified. Own sparse checkout inventory matters for optional reads.
* python rua_r05/results/adapter-import/check.py verified 14 imported files
  and five body kernels. python -m rua_r05.signal_history with the r05-duplex
  and r05-visual simulation paths reproduced ../duplex-history/verified.json
  byte for byte. No additional integration or inference for these checks.
* Test groups overlap. No OpenArm task, cross-body transfer, online use of
  every option, learning or independent acceptance inferred from these checks.
  S013 stays on its source dbab4575. D026–033 use the timing worktree.
