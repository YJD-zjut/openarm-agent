import os,sys,unittest
from pathlib import Path
sys.path[:]=[str(Path(p).resolve())for p in sys.path]
here=Path.cwd();os.chdir('../../r02-int/simulation');l=unittest.defaultTestLoader
r=unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite([
l.discover(str(here/'rua_r05')),
l.loadTestsFromNames(['r04a_watch_test','r04b_live_test','rua_r05m.guard_feedback_test','rua_r05m.resources_test'])]))
sys.exit(not r.wasSuccessful())
