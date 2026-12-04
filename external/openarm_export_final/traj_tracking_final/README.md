# OpenArm 轨迹跟踪控制器（前馈 + PD + 笛卡尔修正）

输入一条关节空间轨迹 CSV，以 50 Hz 跟踪，并输出三轴误差与可视化对比图。

## 实测结果

复杂轨迹（7 关节正弦叠加，峰值 ±0.12 rad，0.226 rad/s）：

| 配置 | 最大误差 | RMS | 关节 RMS |
|---|---|---|---|
| 仅前馈 + PD | 28.31 mm | 13.31 mm | 1.41° |
| **+ 笛卡尔修正** | **15.31 mm** | **6.73 mm** | **1.17°** |

对照：开环回放同类轨迹 26~34 mm；PE 策略直接闭环 8.5 mm。

## 控制结构

```
每条轨迹点：MIT{ kp, kd, q_ref + Δq_cart, dq_ref, tau_g }
  Δq_cart = clamp(cart_gain · J⁺(p_ref − p_meas), ±max_cart_corr)
  dq_ref  = 轨迹速度（CSV 提供或数值微分）
  tau_g   = 重力前馈（CSV 提供或模型计算）
```

## 依赖

同 `cartesian_point_final`：ROS 2 Humble、`openarm_can`、KDL/urdfdom/Eigen、
`gravity_model_final.hpp`、URDF 与 payload CSV。

## 编译与运行

```bash
docker cp openarm_export/traj_tracking_final openarm_humble:/home/ros/ros2_ws/experiments/
# 容器内
cd ~/ros2_ws && source /opt/ros/humble/setup.bash
cmake -S experiments/traj_tracking_final -B /tmp/tt_build
cmake --build /tmp/tt_build -j2
```

### 用内置生成器跑复杂轨迹

```bash
/tmp/tt_build/openarm_traj_track_final \
  --gen --duration 15 --amp 0.12 --freq-scale 3 \
  --cart-gain 1.0 --max-cart-corr 0.04 \
  --execute --log /tmp/track.csv
```

### 跟踪自己的轨迹 CSV

CSV 表头需含 `time_s`（或 `t`）与 `q1..q7`；`dq1..dq7` 与 `tau_g1..tau_g7` 可选，
缺失时分别用中心差分和重力模型补。

```bash
/tmp/tt_build/openarm_traj_track_final \
  --csv /path/to/traj.csv --speed 1.0 --cart-gain 1.0 \
  --execute --log /tmp/track.csv
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `--speed` | 1.0 | >1 时按倍数放慢（时间缩放） |
| `--cart-gain` | 0 | 笛卡尔修正增益，0 关闭 |
| `--max-cart-corr` | 0.02 | 关节修正限幅（rad） |
| `--amp` / `--freq-scale` | 0.10 / 1.0 | 生成器参数 |

## 绘图

```bash
python plot_tracking.py --log track.csv --title "my run"
```

输出 `track_3d.png`（3D 路径对比，颜色=误差）和 `track_axes.png`
（X/Y/Z 分轴，虚线=参考、实线=实测、下方=误差）。

## 已知问题与改进方向

1. **低速粘滑**：关节速度 <0.1 rad/s 时出现阶梯运动，误差可放大到 30 mm。轨迹不要过慢。
2. **动态滞后**：误差峰值出现在参考速度最大处，`dq_des` 前馈不足以完全补偿。
   加逆动力学前馈（目前只有重力项）可望把 RMS 降到 3~4 mm。
3. **修正引入抖动**：Y 轴误差带出现高频毛刺，对修正项做低通滤波可改善。

## 安全

唯一 CAN owner（flock）、关节故障与总线检查、Ctrl+C 受控保持、失能前需人工确认。
