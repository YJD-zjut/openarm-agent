from audit18e import *
from rounds18i import cases,directory
for key in ("J","P3","C3","J3"):
    env=OffScreenRenderEnv(bddl_file_name=str((directory(key)/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset()
        for group in sys.argv[1:] or ["IB18f","II18f","IE18f","IV18f"]:
            f=R/group/key/'run.json'
            if f.exists() and (R/read(f)['run']/'events.json').exists():inspect(env,f)
    finally:env.close()
