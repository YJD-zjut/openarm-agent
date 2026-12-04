"""Decode only ROS constructor literals in the fixed sealed scene, never eval."""
import ast
from rosidl_runtime_py.utilities import get_message

PACKAGES = {'moveit_msgs','sensor_msgs','std_msgs','builtin_interfaces','geometry_msgs',
            'shape_msgs','object_recognition_msgs','trajectory_msgs','octomap_msgs'}


def parse_scene(text):
    def visit(n):
        if isinstance(n,ast.Constant) and isinstance(n.value,(str,int,float,bool,bytes,type(None))):return n.value
        if isinstance(n,(ast.List,ast.Tuple)):return [visit(x) for x in n.elts]
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return -visit(n.operand)
        if isinstance(n,ast.Call) and not n.args:
            f=n.func
            if (isinstance(f,ast.Attribute) and isinstance(f.value,ast.Attribute)
                and isinstance(f.value.value,ast.Name) and f.value.attr=='msg'
                and f.value.value.id in PACKAGES and not f.attr.startswith('_')
                and all(k.arg and not k.arg.startswith('_') for k in n.keywords)):
                cls=get_message(f'{f.value.value.id}/msg/{f.attr}')
                return cls(**{k.arg:visit(k.value) for k in n.keywords})
        raise ValueError('Unsupported ROS scene literal')
    return visit(ast.parse(text.strip(),mode='eval').body)
