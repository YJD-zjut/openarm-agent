from audit18e import *
from fixtures18f import cases,directory
for key in cases:
    env=OffScreenRenderEnv(bddl_file_name=str((directory(key)/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset()
        for group in sys.argv[1:] or ['Q18f','G18f','L18f','T18f']:
            f=R/group/key/'run.json'
            if f.exists() and (R/read(f)['run']/'events.json').exists():inspect(env,f)
    finally:env.close()
