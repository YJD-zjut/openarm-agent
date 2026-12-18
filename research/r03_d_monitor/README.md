# R03-D Monitor研发

起点95bf843，管理7bc78b9d §13，D-M01–06已认领。实际实现/样例执行Monitor，尚未Scientist独立复核。首次模块simulation/rua_perception/observation.py直接复用simulation/viewpoint10.py的MetricView和已有View.geometry，无控制句柄。调用环境PYTHONPATH=src:integrations/codex_openarm_mcp/src:simulation，系统Python+NumPy/SciPy/cv2即可。

首次实际数据调用源为原J054102/0.npz，原SHA a8873cb716af29df78403fc1b3eecb7ea3feb2aa5115e0f8452f6fa5d701e2c3。两相机各查询100×100原生ROI和可见几何，输出附相机/状态/时间及历史标记，不注入评价对象身份。ROI保留源像素与更新内参，明确无新capture；geometry沿原滤波/PCA实现，未知完整尺寸和姿态。只证明保存快照上的真实接口调用，不是新模型/物理积分、在线分割或任务成功。下一步补负控、接Self/World信息和可运行独立本地仿真，零积分样例非D-M05最终交付。

实际接口反例测试4项通过：错身体身份/时刻、非法ROI/内参、mask类型/尺寸/空区域拒绝；合法历史ROI仍可访问并明确历史，拷贝返回值不污染源深度。不是强制最新观测或任务阶段门槛。

隔离运行现状：已有lerobot Python3.12/MuJoCo3.6及SciPy/PIL/cv2可复用；Panda的robosuite/LIBERO包缺失。项目另有OpenArm model/vision原生MuJoCo入口，已定位stock.urdf但pedestal/bimanual.xml及关联mesh尚未定位。下一步优先恢复原资产/适配已有环境，不将替换mesh的几何模型当真实机器人碰撞/操作证据。环境缺口只影响对应仿真实验，观测/几何开发继续。
