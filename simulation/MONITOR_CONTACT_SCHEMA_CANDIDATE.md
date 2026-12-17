# [Monitor][H] Narrow contact schema candidate

Base c598c369f6e7f9cadaf08016148629f6e6ed1e3e. Contributor and self-test executor: Monitor. Independent reviewer: none yet. Not production integration or independent acceptance. Original scientist execution records unchanged.

Independent review found that the returned contact_facts packet has strict boolean validation but audit-side dict equality accepts integer 0/1 as False/True. Initial and observation-only Local.current also exposed malformed flags without this schema check.

This candidate applies the same three-key/exact-bool schema to all new-format audit rows (including init) and window46 Local.current. It retains independent physical protection, controller, thresholds, task policy and score. Old non-window transport behavior remains unchanged. Legacy rows missing the new field already need original-reader/version discipline; an explicit compatibility/version strategy is required before formal integration. Same-source coherent errors remain undetectable by matching hashes/schema alone.

Run the zero-integration self-test using existing NumPy/SciPy and compact evidence from the management review:

    python simulation/r01_monitor_contact_schema_test.py /path/to/compact-evidence

Positive actual B7/contact C/hold/release boundaries remain accepted; audit bool/int, missing/extra and malformed initialization/read flags are rejected. The test uses exact Local.current AST with a synthetic parent body read, not the live transport. No inference, physics or hardware. No claim that this makes contact evidence independent or fixes observation timestamps/batch error recovery.
