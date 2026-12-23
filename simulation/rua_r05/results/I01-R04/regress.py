"""Reconstructed coverage, not an assertion of unlogged historical ordering."""
import subprocess
import unittest
from unittest.mock import patch
import mujoco

report=subprocess.check_output(['git','show','b2a069ba:simulation/R04A_REPORT.md'],text=True)
line,=[s for s in report.splitlines() if s.startswith('python -m unittest r04_handoff_test ')]
base=line.split()[3:]
additional=['r04a_scope_test','r04b_test']
rest='r04b_live_test r04b_phase_test r04b_pose_test r04b_previews_test r04b_refresh_test r04b_tasks_test'.split()
ok=True
with patch.object(mujoco,'mj_step',side_effect=AssertionError('physical integration forbidden')) as step:
    for group in [base+additional,rest]:
        print('modules',*group,flush=True)
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(group))
        ok &= result.wasSuccessful() and not result.skipped
    step.assert_not_called()
raise SystemExit(not ok)
