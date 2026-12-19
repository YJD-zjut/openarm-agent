#!/usr/bin/env bash
# Read-only. Reconcile physical jobs separately.
set -euo pipefail
cd "$(dirname "$0")"
python="../../../v10/benchmark/bin/python"
export PYTHONPATH=.:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor:rua_g2
"$python" -m unittest r03g2_test r03g_test r03c_test r03d_support_test rua_g2.test_service rua_g2.test_bridge rua_g2.test_load
"$python" r03g2_review.py
"$python" r03g2_limits.py
"$python" rua_g2/transfers.py
