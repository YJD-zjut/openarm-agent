# R08 OpenArm and runtime experiments

Monitor [HC] · isolated candidates. R08 §8 in the management repository records execution, version, ownership, evaluation and archive status. Scientist owns integration. Do not launch from historical requests. No live hardware, training or production change.

## D1

The previous S42 profile already used temporal delegation of the Torch delta recurrence. Its **first recorded failure** was in the post-recurrence gate, with over 5 GiB of inactive split blocks. We contrast a change to row-local activation lifetime with a separate change to allocation policy. Neither observation establishes the cause by itself.

* [Transformers 5.3.0](https://github.com/huggingface/transformers/blob/v5.3.0/src/transformers/models/qwen3_5/modeling_qwen3_5.py) (Apache-2.0) and pinned installed file SHA in gate_rows.py. The original GatedDeltaNet flattens to complete head rows before the unfused Qwen3_5RMSNormGated. Its variance reduces over the last dimension only. Delegating full rows keeps normalization and elementwise gating within the same original module. The 136044 × 32 × 128 single float32 intermediate would occupy 2.076 GiB. We allocate one result buffer and delegate smaller, exhaustive row ranges. No new normalization math. This does not apply to attention, training or arbitrary fused implementations.
* [PyTorch 2.6 memory management](https://docs.pytorch.org/docs/2.6/notes/cuda.html#optimizing-memory-usage-with-pytorch-cuda-alloc-conf) (BSD-style). The experimental expandable segments option may reduce unused tails for changing sizes. Verify actual segments separately. Its availability and effects are device dependent. No global configuration change.
* Project-specific workers extend the frozen S40 deployment of rua_r05m.delta_sequence_worker. Keep the same processors, image tokens, attention, convolution, recurrence, masks, KV, generation and monitored service. Fingerprint actual prepared input before inference. Distinguish failure latency, first token, full delivery, service exit and ownership release. Only compare generation if obtained. Distinct GPUs and allocator history remain confounds.
