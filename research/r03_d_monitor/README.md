# R03-D Monitor研发

起点95bf843，管理7bc78b9d §13，D-M01–06已认领。实际实现/样例执行Monitor，尚未Scientist独立复核。首次模块simulation/rua_perception/observation.py直接复用simulation/viewpoint10.py的MetricView和已有View.geometry，无控制句柄。调用环境PYTHONPATH=src:integrations/codex_openarm_mcp/src:simulation，系统Python+NumPy/SciPy/cv2即可。

首次实际数据调用源为原J054102/0.npz，原SHA a8873cb716af29df78403fc1b3eecb7ea3feb2aa5115e0f8452f6fa5d701e2c3。两相机各查询100×100原生ROI和可见几何，输出附相机/状态/时间及历史标记，不注入评价对象身份。ROI保留源像素与更新内参，明确无新capture；geometry沿原滤波/PCA实现，未知完整尺寸和姿态。只证明保存快照上的真实接口调用，不是新模型/物理积分、在线分割或任务成功。下一步补负控、接Self/World信息和可运行独立本地仿真，零积分样例非D-M05最终交付。
