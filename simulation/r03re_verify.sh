#!/bin/bash
# Run from simulation. P must point to the benchmark python.
set -eo pipefail
$P r03re_audit.py |cmp - r03c_data/RE01-02-review.json
$P r03f_open_score.py|cmp - r03c_data/FS55-review.json
$P r03f_phase_review.py|cmp - r03c_data/FS51-54-review.json
$P -m unittest -v r03f_open_test r03f_alignment_test r03f_history_effect_test r03f_wire_cost_test r03c_terminal_test r03f_duration_test r03f_opportunity_test r03d_support_test r03f_clearance_test r03f_handoff_test r03f_isolated_test r03b_test r03f_reg r03f_test r02_s_session_test rua_f.test_contract r03re_test
