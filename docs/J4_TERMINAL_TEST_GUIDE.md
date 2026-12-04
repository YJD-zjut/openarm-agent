# 右臂J4：操作员终端测试

最新更新：本文件下面50秒/10秒检查的说明为旧版。现在`--test`正常往返为38秒，每端保持6秒，前后各3秒检查；默认外环关闭。新增J4保持外环命令与状态连续接入说明见 `docs/J4_HOLD_OUTER_TEST_GUIDE.md`。启动流程不变，当前已启动的机械臂不用重启。

更新：`--test`现在包含正常结束后的平滑返回，完整流程为2秒初始保持、12秒抬升、12秒保持、12秒返回本轮起始参考、12秒保持，共50秒。另有独立前后保持检查。异常/Ctrl+C不强行返回。

这套命令供操作员亲自执行。编写本流程时没有启动CAN、驱动或运动。

本轮只测右臂：保留原MIT增益、名义零目标速度、原生重力补偿；不开笛卡尔修正和新增启动前馈。J4用12秒五次曲线抬到绝对30°，保持12秒，再用12秒返回本轮起始参考并保持12秒；另有2秒初始保持，共50秒。其他六关节参考固定（不是机械锁定）。正常完成会归位，不循环。30°表示现有关节反馈坐标中的绝对角度，电机零点不变。

## 终端1：电源关闭时整理旧进程并初始化CAN FD

先保持机械臂电源关闭、机械臂下垂。脚本的`--power-off`是你对电源已关的声明，不是断电命令；不能在通电保持时使用。

```bash
cd /home/yjd/openarm_skill_graph_demo
source /opt/ros/humble/setup.bash
source generated/stage3_encoder_observer_20261109/install/setup.bash
bash scripts/j4_terminal_can.sh --power-off
```

sudo需要密码时在本地终端输入，不要粘贴给助手。脚本只在此断电前提下退出旧ros2_control_node，并核对右USB1-1.1、左USB1-1.2的CAN命名，配置can0/can1为1Mbps仲裁、5Mbps数据、FD、队列32。它不调用任何写电机参数的初始化脚本。

看到`CAN_READY`后，打开机械臂电源，仍保持下垂，再打开终端2。任何一步报错则先停在该步，不继续。

## 终端2：加载原硬件插件，保持该终端运行

```bash
cd /home/yjd/openarm_skill_graph_demo
source /opt/ros/humble/setup.bash
source generated/stage3_encoder_observer_20261109/install/setup.bash
ros2 launch /home/yjd/openarm_skill_graph_demo/scripts/stage3_encoder_observer_unconfigured.launch.py
```

该launch不自动激活硬件。等controller_manager服务就绪（终端日志显示硬件初始化完成）后到终端3，不关闭终端2。不启动MoveIt、JTC、旧外环或其他运动发布程序。

## 终端3：右臂原位激活与保持检查

```bash
cd /home/yjd/openarm_skill_graph_demo
source /opt/ros/humble/setup.bash
source generated/stage3_encoder_observer_20261109/install/setup.bash
python3 scripts/j4_terminal_test.py --startup
```

本命令复用原启动检查器：核查新鲜disabled反馈、下垂实际姿态、inactive参考同步后原位激活右臂及原夹爪保持；观察14秒，再加载原三个控制器并独立检查10秒保持。左臂不激活。它不是J4抬升命令。

仅在看到`STARTUP_PASS`时继续执行下面一条；如报`STOP`/错误，粘贴报错和`LOG_DIR`，不要反复启动。原检查器报告里的历史rollback标签不是本次增益变更。

## 同一个终端3：一次J4抬升测试

```bash
python3 scripts/j4_terminal_test.py --test
```

先做10秒被动保持检查、核对原三个控制器、重新绑定实时参考和实际关节状态，随后自动执行50秒有限往返轨迹。无需手动发布话题，也无需另开guard终端。终端每秒显示：时间、名义J4目标角、实际角、误差、实际反馈速度。

零附近的位置码32767解码为−0.000190738rad，但其原有编码区间中心为0；程序沿用现有core.hpp的区间中心表示，保持同一个电机位置码，不清零电机。若实际负角明显超出该量化区间或其他关节超出模型限位，程序拒绝运动，不擅自改限位或零点。

结束后打印`J4_RESULT_BEGIN`/`J4_RESULT_END`之间的JSON，包含七关节初末位置、目标角、J4实际行程、线上发送—反馈最大差、保持误差和跨度、速度、effort与前馈范围、其他关节变化及编码器FK结果。线上实际目标与名义值可相差一个位置码，已分别列出。effort不当作独立实测力矩/电流，FK不代表真实TCP精度。

最后再做10秒独立保持，打印`FINAL_HOLD_PASS`及当前实际线上J4目标/反馈。每次运行写入唯一时间戳日志目录，不覆盖此前原始数据。总结中的`completed=true`只表示轨迹程序正常完成，不代表J4性能通过。

## 粘贴内容

把`J4_RESULT_BEGIN`到`J4_RESULT_END`整段、`FINAL_HOLD_PASS`或报错、日志目录粘贴给助手即可。若启动阶段失败，粘贴该阶段报错即可；不要继续运动。

测试正常结束后恢复本轮起始参考；这不保证实际位置无残差，程序会分别报告。异常中止后不强行返回，原驱动继续保持最后发出的参考。Ctrl+C只停止测试继续推进参考，不等同硬件急停；不要通过关闭终端2来尝试停车。需要回下垂时沿用现场停机/支撑方式，不自行发送旧轨迹。下一次不要直接重跑本测试，因为这时已不是下垂起点。

## 离线自检（可选，无硬件操作）

```bash
python3 scripts/j4_terminal_test.py --self-test
```

已验证五次曲线起终点、单调性、六关节参考不变、限位、速度/加速度、异常起点拒绝、零附近同码编码；历史CSV统计和未写完尾行解析通过。沿用已编译外环二进制，新增代码仅做绑定、调度、显示和日志分析；未用这套新终端封装进行真机测试。


## 当前已停在30°：只执行一次返回，不重启

保持现有驱动终端运行，不执行CAN初始化或`--startup`。在测试终端执行：

```bash
cd /home/yjd/openarm_skill_graph_demo
source /opt/ros/humble/setup.bash
source generated/stage3_encoder_observer_20261109/install/setup.bash
python3 scripts/j4_terminal_test.py --return-from logs/j4_terminal_raise_20261113_154018
```

本次从实时核查的约30°线上参考，连续返回原实验起始线上参考2.611904°，2秒保持+12秒返回+12秒保持，共26秒；前后另各10秒被动检查。其他六个关节的参考码不变，MIT/重力不变。先检查当前驱动PID与原日志一致、七关节线上参考与原末状态完全一致；如期间断电重启或改变过参考则拒绝旧日志返回，不猜测新起点。

返回目标是原低位**控制参考**，不是强制机械零位。终端显示`RETURN_REFERENCE_PASS`和实际回位残差；控制参考恢复不等于实际位置完全复现。请粘贴结果JSON、RETURN_REFERENCE行和FINAL_HOLD结果。

以后每轮`--test`默认在正常结束时返回该轮实时绑定的起始参考，不再需要每轮重启。每轮仍由操作者单独调用，不自动连续试验。本次只执行上面的返回命令，不追加下一轮抬升。
