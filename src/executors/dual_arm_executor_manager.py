from __future__ import annotations


class DualArmExecutorManager:
    def __init__(self, executors_cfg: dict, executor_registry: dict, detector_registry: dict):
        self.executors_cfg = executors_cfg
        self.executor_registry = executor_registry
        self.detector_registry = detector_registry

    def active_executor_name(self, skill_name: str) -> str:
        try:
            return self.executors_cfg[skill_name]["active"]
        except KeyError as exc:
            raise ValueError(f"No active executor configured for {skill_name}") from exc

    def get_executor(self, skill_name: str):
        name = self.active_executor_name(skill_name)
        try:
            return self.executor_registry[name]
        except KeyError as exc:
            raise ValueError(f"Executor implementation not registered: {name}") from exc

    def get_detector(self, detector_name: str | None = None):
        active = detector_name or self.active_executor_name("detect_blocks")
        try:
            return self.detector_registry[active]
        except KeyError as exc:
            raise ValueError(f"Detector implementation not registered: {active}") from exc
