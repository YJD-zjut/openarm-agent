"""Geometry imports need no demo task planner. Keep legacy exports on demand."""
__all__ = ['InstructionPlanner', 'SkillGraphValidator']


def __getattr__(name):
    if name == 'InstructionPlanner':
        from .instruction_planner import InstructionPlanner
        return InstructionPlanner
    if name == 'SkillGraphValidator':
        from .skill_graph_validator import SkillGraphValidator
        return SkillGraphValidator
    raise AttributeError(name)
