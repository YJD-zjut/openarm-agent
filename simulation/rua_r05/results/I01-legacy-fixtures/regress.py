"""Exact selected legacy regression command, with integration forbidden."""
import unittest
from unittest.mock import patch
import mujoco

names=('r04_archive_test r04_event_test r04_handoff_test r04_workspace_test '
       'r04a_arguments_test r04a_isolation_test r04a_pair_test r04a_scope_test '
       'r04a_watch_test r04b_live_test r04b_phase_test r04b_pose_test '
       'r04b_previews_test r04b_refresh_test r04b_tasks_test r04b_test').split()
with patch.object(mujoco,'mj_step',side_effect=AssertionError('physical integration forbidden')):
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromNames(names))
raise SystemExit(not result.wasSuccessful())
