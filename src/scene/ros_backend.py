"""MoveIt service adapter. Construct explicitly in a sourced ROS environment.

This adapter changes planning geometry only; it cannot send joint/gripper commands.
Service timeout is a caller-supplied transport parameter, not a motor stop rule.
"""
from copy import deepcopy


def ros_fields(value):
    """CollisionObject.operation is ROS octet (one byte), not uint8."""
    if isinstance(value, dict):
        return {k: bytes([v]) if k == 'operation' and isinstance(v, int)
                else v.encode('latin1') if k == 'operation' and isinstance(v, str)
                else ros_fields(v) for k, v in value.items()}
    if isinstance(value, list): return [ros_fields(v) for v in value]
    return value


class MoveItSceneBackend:
    def __init__(self, node, *, timeout_sec, isolated=False):
        from moveit_msgs.srv import ApplyPlanningScene, GetPlanningScene
        self.node, self.timeout = node, timeout_sec
        self.Apply, self.Get = ApplyPlanningScene, GetPlanningScene
        prefix = '/openarm_mcp_planning/' if isolated else '/'
        self.apply_client = node.create_client(ApplyPlanningScene, prefix+'apply_planning_scene')
        self.get_client = node.create_client(GetPlanningScene, prefix+'get_planning_scene')

    def _call(self, client, request):
        import rclpy
        if not client.wait_for_service(timeout_sec=self.timeout):
            raise RuntimeError('scene_service_unavailable')
        future = client.call_async(request)
        rclpy.spin_until_future_complete(self.node, future, timeout_sec=self.timeout)
        if not future.done() or future.result() is None:
            raise RuntimeError('scene_service_outcome_unknown')
        return future.result()

    def read(self, *, planning_context=False):
        from moveit_msgs.msg import PlanningSceneComponents
        from rosidl_runtime_py.convert import message_to_ordereddict
        request = self.Get.Request()
        request.components.components = (PlanningSceneComponents.WORLD_OBJECT_GEOMETRY
            | PlanningSceneComponents.ROBOT_STATE_ATTACHED_OBJECTS)
        if planning_context:
            request.components.components |= (PlanningSceneComponents.ROBOT_STATE
                | PlanningSceneComponents.TRANSFORMS | PlanningSceneComponents.ALLOWED_COLLISION_MATRIX
                | PlanningSceneComponents.LINK_PADDING_AND_SCALING | PlanningSceneComponents.OCTOMAP
                | PlanningSceneComponents.SCENE_SETTINGS)
        return deepcopy(dict(message_to_ordereddict(self._call(self.get_client, request).scene)))

    def apply(self, diff):
        from rosidl_runtime_py.set_message import set_message_fields
        request = self.Apply.Request()
        set_message_fields(request.scene, ros_fields(diff))
        return self._call(self.apply_client, request).success
