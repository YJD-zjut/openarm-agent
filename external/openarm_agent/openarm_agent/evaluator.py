from .schemas import Skill


def complete(scene, goal, skill, result):
    return (skill is Skill.VERIFY and result["ok"]
            and scene.contents.get(goal["object_id"]) == goal["destination_id"])
