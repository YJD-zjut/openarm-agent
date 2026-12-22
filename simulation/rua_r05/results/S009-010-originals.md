# S009/S010 included original-byte handoff [Scientist][HC]

Contributor, executor and byte-checker: Scientist. Independent scientific review:
pending Monitor. Scope: closed original episodes at source29b8ab97, not S011/012.
S009 ends unknown/locked after actual payload contact. S010 exits on a missing
optional historical artifact after its first task; cleanup is not normal completion.
Neither original result is replaced by later code or trials.

`S009-010-originals.tar.xz`:16131476 bytes,
SHA256 `5fdee1e826774b169d284072c1350eb401fe58649066563e7aadb96749239109`.
Existing `r02_pack` PNG dedup plus `rua_r05.handoff` gzip sampling preservation.
350 included originals, including163 model wires, restored and SHA checked.
The158 unavailable files are listed individually; principally raw NPZ/XML.
This compact pack is **not a full backup**. Complete originals remain under
`/home/yjd/openarm_agent/sim_ws/hc/r05-common/simulation/runs/`:
`606f203938e94520b030654e9511406b` and `d2eaff77d66144ac870c593ee9b29281`.
No full off-device backup is claimed, and no original is deleted.

```sh
python -m rua_r05.check_review_pack rua_r05/results/S009-010-originals.tar.xz
```

This checks bytes only, with no extraction, model calls or physics. The checker
now detects actual manifest locations instead of assuming S001–003, handles
wrapper directories and compressed independent samples. Three focused tests
cover both layouts, omissions, altered content and unsafe member paths. Original
S001–003 pack still verifies278 included files/100 unavailable, unchanged.
The full local R05 suite also passes68 tests using the established original
fixture directory and original dependency roots; not a server/runtime claim.

Monitor: independently inspect original user tasks, first/follow-up boundaries,
first transfer physical samples, second payload contact, unknown feedback, S010
pending closure_history, actual sheet activation (zero), and original model costs.
Do not infer sheet benefit, full-task success or cognition supervision from the
archive verifier, tool status or model final answer.
