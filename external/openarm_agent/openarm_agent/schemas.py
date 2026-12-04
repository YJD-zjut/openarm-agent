from enum import Enum


class Skill(str, Enum):
    OBSERVE = "observe"
    OBSERVE_GLOBAL = "observe_global"
    MOVE_TO_OBSERVATION_POSE = "move_to_observation_pose"
    OBSERVE_LOCAL = "observe_local"
    VISUAL_ALIGN = "visual_align"
    PREPARE_GRASP = "prepare_grasp"
    PREPARE_PLACE = "prepare_place"
    TRANSPORT = "transport"
    VERIFY_GRASP = "verify_grasp"
    VERIFY_PLACE = "verify_place"
    STOP = "stop"
    APPROACH = "approach"
    GRASP = "grasp"
    LIFT = "lift"
    RETREAT_FOR_OBSERVATION = "retreat_for_observation"
    MOVE = "move"
    PLACE = "place"
    VERIFY = "verify"


def enum_object(**fields):
    return {
        "type": "object",
        "properties": {name: {"type": "string", "enum": list(values)}
                       for name, values in fields.items()},
        "required": list(fields),
        "additionalProperties": False,
    }


def validate(data, schema):
    fields = schema["properties"]
    if type(data) is not dict or data.keys() != fields.keys():
        raise ValueError("Unexpected structured output fields")
    for key, field in fields.items():
        value = data[key]
        if (type(value) is not str or
                ("enum" in field and value not in field["enum"]) or
                len(value.strip()) < field.get("minLength", 0) or
                len(value) > field.get("maxLength", float("inf"))):
            raise ValueError(f"Invalid value for {key}")
    return data
