from .schemas import Skill
from .skill_graph import available


class MockExecutor:
    def __init__(self, scene, fail_grasp_once=False):
        self.scene = scene
        self.approach_targets = []
        self.fail_grasp_once = fail_grasp_once
        self.registry = {
            Skill.OBSERVE: self.observe, Skill.APPROACH: self.approach,
            Skill.GRASP: self.grasp, Skill.LIFT: self.lift,
            Skill.MOVE: self.move, Skill.PLACE: self.place, Skill.VERIFY: self.verify,
        }

    def execute(self, skill, params):
        scene = self.scene
        if (skill is Skill.OBSERVE and type(params) is dict
                and params.keys() == {"object_id"}
                and type(params["object_id"]) is str
                and skill in available(scene, params)):
            return self.registry[skill](params["object_id"], None)
        if (not isinstance(skill, Skill) or skill not in self.registry
                or type(params) is not dict
                or params.keys() != {"object_id", "destination_id", "relation"}
                or any(type(value) is not str for value in params.values())
                or params["object_id"] not in scene.objects
                or params["destination_id"] not in scene.containers
                or params["relation"] != "inside"):
            raise ValueError("Unknown skill or invalid skill parameters")
        if skill not in available(scene, params):
            raise ValueError("Skill preconditions failed")
        return self.registry[skill](params["object_id"], params["destination_id"])

    def observe(self, obj, dest):
        self.scene.observed = True
        return {"ok": True}

    def execute_approach(self, obj, target):
        if obj not in self.scene.objects:
            raise ValueError("Unknown approach target")
        self.approach_targets.append(target)
        return self.approach(obj, None)

    def approach(self, obj, dest):
        self.scene.approached = obj
        return {"ok": True}

    def grasp(self, obj, dest):
        if self.fail_grasp_once:
            self.fail_grasp_once = False
            self.scene.observed = False
            self.scene.approached = None
            return {"ok": False, "error": "grasp_slip"}
        self.scene.held = obj
        return {"ok": True}

    def lift(self, obj, dest):
        self.scene.lifted = True
        return {"ok": True}

    def move(self, obj, dest):
        self.scene.above = dest
        return {"ok": True}

    def place(self, obj, dest):
        self.scene.contents[obj] = dest
        self.scene.held = None
        self.scene.lifted = False
        self.scene.above = None
        self.scene.approached = None
        return {"ok": True}

    def verify(self, obj, dest):
        return {"ok": self.scene.contents.get(obj) == dest}
