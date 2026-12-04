# OpenArm 直角坐标三点定位控制器

从 HOME 出发，末端依次 **+5 cm X → +5 cm Y → +5 cm Z**，每段到位后测量三轴误差。

## 实测结果（最佳配置，OpenArm v1.0 右臂，can0）

参数：`--mode closed --leg 10 --deadband-mm 1.0 --corr-rate 0.0004 --damp 0.06`

| 点 | ex | ey | ez | \|e\| | 末 2 秒波动带 |
|---|---|---|---|---|---|
| X+ | -0.38 | +0.11 | +0.17 | **0.43 mm** | 0.41 ~ 0.43 |
| Y+ | +0.04 | -0.88 | -0.39 | **0.96 mm** | 0.91 ~ 0.96 |
| Z+ | -0.08 | -0.13 | -0.08 | **0.18 mm** | 0.17 ~ 0.32 |

三个点全部小于 1 mm，波动带宽度 <= 0.15 mm（说明已稳定，不是采样相位运气）。

同一路径的**开环对照**（只走 IK 前馈，无反馈）：`|e| = 13.37 mm`，其中
`ez = -12.98 mm`（重力方向），`ex` 仅 1.17 mm。

### 参数演进（供调试参考）

| 配置 | 结果 | 说明 |
|---|---|---|
| 死区 1.5 mm，rate 0.0004，无阻尼 | 1.13 / 0.71 / 1.37 mm | 被死区卡住，稳定 |
| 死区 0.5 mm，rate 0.0008，无阻尼 | 7.34 / 0.16 / 9.25 mm | 极限环振荡 |
| **死区 1.0 mm，rate 0.0004，damp 0.06** | **0.43 / 0.96 / 0.18 mm** | **最佳** |

关键：`--damp`（速度反馈）是稳定性的关键，缺了它就不能用小死区。

## 控制结构

```
前馈：IK 解出的关节角，用五阶平滑曲线从 HOME 斜坡过渡
修正：corr += clip(J⁺·(目标TCP − 实测TCP), ±corr_rate)，总量限幅 ±max_corr
阻尼：cmd = 前馈 + corr − damp·dq_filtered
```

- MIT 内环：`τ = kp(q_des−q) + kd(0−dq) + τ_gravity`
- 死区内停止积分，避免极限环
- 修正量锚定在 IK 解上，不会积分饱和

## 依赖

- ROS 2 Humble 容器（`/opt/ros/humble`）
- `openarm_can`（colcon 构建，`~/ros2_ws/install`）
- `orocos_kdl` / `kdl_parser` / `urdfdom` / Eigen3
- `gravity_model_final.hpp`（来自 `~/ros2_ws/experiments/openarm_home_hold_ppo_v10_2_final/`）
- 运行时：URDF `src/openarm_description/assets/robot/openarm_v1.0/urdf/example/v1.urdf`
  与 `experiments/openarm_right_payload_final.csv`

## 编译

```bash
# 宿主机
docker cp openarm_export/cartesian_point_final openarm_humble:/home/ros/ros2_ws/experiments/
# 容器内
cd ~/ros2_ws
source /opt/ros/humble/setup.bash
cmake -S experiments/cartesian_point_final -B /tmp/cp_build
cmake --build /tmp/cp_build -j2
```

## 运行

```bash
/tmp/cp_build/openarm_cartesian_point_final \
  --mode closed --leg 10 --deadband-mm 1.0 --corr-rate 0.0004 --damp 0.06 \
  --execute --log /tmp/xyz_log.csv
```

`--mode open` 是开环对照（只走 IK 前馈，无反馈），实测误差 **13.4 mm**；
闭环约 **0.5~1.4 mm**，差约 10 倍。

### 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--step-mm` | 50 | 每段位移 |
| `--leg` | 5.0 | 每段总时长（秒） |
| `--ramp` | 2.5 | 前馈斜坡时长 |
| `--deadband-mm` | 1.0 | 进入死区停止积分 |
| `--corr-rate` | 0.0004 | 每周期积分速率（rad） |
| `--max-corr` | 0.08 | 积分总量限幅 |
| `--damp` | 0.06 | 速度反馈阻尼（秒） |

## 安全

- 唯一 CAN owner（`flock` 排他锁）
- 启动时检查关节无故障、总线健康
- Ctrl+C 进入受控保持，再按回车才失能
- 每次运动前打印目标与 IK 残差，`ik_residual` 应接近 0
