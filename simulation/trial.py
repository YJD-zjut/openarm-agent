from backend import *


def trial(cfg):
    s = Sim(cfg)
    try:
        s.get_robot_snapshot()
        print(s.run, s.inspect_scene())
        p = s.prepare_grasp_preview()
        print(p)
        o = s.dispatch("execute_grasp_attempt", preview_id=p["preview_id"])
        print(o["status"], o.get("reason"), o.get("alignment"), s.d.qpos[18:21])
        s.get_robot_snapshot()
    except ValueError as e:
        print(str(e))
    finally:
        s.close()


if __name__ == "__main__":
    trial({})
