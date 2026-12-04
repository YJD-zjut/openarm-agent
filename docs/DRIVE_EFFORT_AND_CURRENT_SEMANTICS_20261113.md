# 驱动effort、电流与限制语义核查（2026-11-13）

> 后续更新：已找到厂家V1.4完整协议，KT=0与OC比例的语义已得到公开文档解释，并完成J4 NPP/Flux两次只读。请以 docs/DRIVE_SELF_DIAGNOSIS_PUBLIC_FINDINGS_20261113.md 的新增结果为准；本文保留初轮检索边界。

本轮仅复用SDK、历史寄存器原始回包、已有厂家手册，并核对公开原文。没有ROS/CAN I/O、参数写入、使能/失能、运动、换模式或固件升级；没有联系或发送材料给外部人员。11月9日寄存器记录是历史证据，不冒充本轮实时读取。

**结果：可以确认effort对应厂家协议定义的扭矩反馈字段，以及几个易误解寄存器的用途；仍不能确认本机确切固件的扭矩反馈取得方式、独立实际电流读口及正在限流标志。因此没有依据修改KT/OC/IQ参数，也不能将5.258直接当成独立测量的真实输出轴Nm。**

## 已确认

1. 厂家把标准反馈帧的12位T字段定义为输出扭矩。OpenArm SDK线性解码该字段，保存state_tau，get_torque直接返回，ROS硬件read再赋给effort；主机没有用MIT公式合成这个反馈字段。来源：[非P手册反馈帧](https://damiao.enactic.ai/en/products/hardware/dm-j4340-2ec-v1.0/#feedback-frame)，本机代码链见下列文件。
2. MIT协议描述了位置/速度误差及前馈经计算后送入电流环，但所查手册没有给出T反馈究竟来自哪一级测量或计算，也未提供本机固件的轴端转矩标定公式。因而“字段被命名为扭矩”与“真实输出轴转矩已独立确认”必须分开。来源：[4340P原中文手册，第4–7页](https://damiao.enactic.ai/en/assets/files/dm-j4340p-2ec-v1.0-zh-8460bcc658b2f0e8830a63d4dffc18df.pdf#page=4)。
3. 公开寄存器附录将TMAX列为映射范围，IQ_c1列为电流环增强系数，OC_Value列为过流保护字段，KT_Value列为扭矩系数，GREF列为齿轮力矩效率；p_m/xout是位置。来源：[原中文手册，第13–14页](https://damiao.enactic.ai/en/assets/files/dm-j4340p-2ec-v1.0-zh-8460bcc658b2f0e8830a63d4dffc18df.pdf#page=13)。已核对表格页与本机枚举，不用含糊的变量名推断单位。

附录及当前SDK列出的字段里，未找到可直接确认为本批固件独立实测Iq/相电流、MIT电流上限和实时限流中标志的只读接口。这是对已查资料的限定结论，不声称所有新固件或厂内工具都没有这些能力。不猜空白RID，不尝试写参数或切换到其他控制模式取数。

## 本机历史回包与含义边界

J4记录（2026-11-09）：CTRL_MODE1、PMAX12.5、VMAX10、TMAX28、Gr40、GREF1、KT_Value0、OC_Value约0.8、IQ_c1=2500、I_BW1000；sw_ver原始ASCII为5117，sub_ver52。七轴KT0/OC0.8/IQ2500均相同；固件按三组家族分别6417/5117/5017。原始sw_ver字节不是已经确认的版本命名，不自行解释成版本号或物理型号。

|字段|能说什么|不能说什么|
|---|---|---|
|TMAX28|SDK与历史驱动反馈的扭矩映射范围一致|28就是实际可用力矩/当前硬限额|
|IQ_c1=2500|电流环相关系数读数|2500mA电流上限|
|OC_Value≈0.8|保护相关、公开范围为比例形式|0.8A；或可不经本机固件定义直接换成安培|
|KT_Value=0|七轴共有历史读数；需固件解释|转矩系数真的为零、该电机损坏；或自行假定零必然表示出厂常数|
|GREF1 / Gr40|驱动内齿轮参数历史值|可将ROS effort直接乘40得到真输出力矩；或重新换算当前关节位置|
|state1 / 无过流故障|记录未报该保护故障|没有发生电流调节、饱和或其他内部限制|

物理版本仍未唯一确认：SDK的DM4340_48V名称是兼容编码profile，历史SN/hw_ver为0，不等于实际铭牌/出厂BOM证明。厂家不同型号手册不能直接替代该批硬件固件的标定和限流关系。

## 对5mm失败证据的更新

5mm X记录中J4反馈5.258、MIT名义估算5.280，相关性很高；现在可更准确地称它为“厂家定义的扭矩反馈字段”，而非完全未知的量。但公开名称仍不能区分：实测电流推算、驱动内部目标/估算量，或有其他固件标定。因此：

- 发送和反馈字段随控制作用变化、位置出现长平台，是已证实的现象。
- 这不支持继续把问题简单归为主机没发目标或仅名义时间过快。
- 与低速静态阻力/传动迟滞一类响应相符，但目前不能单凭effort排除真实输出不足或内部限制，也不能直接确认摩擦为根因。
- 暂无证据认定本机某个限流寄存器配置错误；不能修改OC、KT、IQ、GREF来试错。

该字段语义缺口11月9日就已部分存在，本轮复用旧审计，没有重复做21字段硬件读取。新增价值是把它与实际5mm失败的命令/反馈/effort时序结合，明确哪些判断能成立、哪些尚缺证据；不将文档查询包装成已经修复ACT能力。

## 后续仅保留三个精确问题

已整理在 `docs/DRIVE_FIRMWARE_3_QUESTIONS_20261113.md`，未发送：

1. 对本批固件，12位T反馈来自实测哪一项，转换到电机轴/输出轴的公式是什么？有无独立Iq/相电流只读状态及其单位？
2. KT0、OC0.8、GREF1在这些固件中的确切语义和标定默认行为是什么？
3. MIT下真实电流/扭矩限制、是否正在限制，哪个已支持的只读状态能证明？

这三项未确认前，不建议再添加补偿或启动新轨迹。应优先取得与实际交付型号/固件匹配的定义；若需外部联系，必须由用户另行明确授权，本轮不发送消息。也不为读取串口启动信息擅自重启当前机械臂。

## 可复核本地来源

- SDK反馈入口：generated/stage3_encoder_observer_20261109/src/openarm_can/src/openarm/damiao_motor/dm_motor_device.cpp。
- Motor存储/getter：同SDK的src/openarm/damiao_motor/dm_motor.cpp、include/openarm/damiao_motor/dm_motor.hpp。
- ROS effort：generated/stage3_encoder_observer_20261109/src/openarm_hardware/src/v10_simple_hardware.cpp。
- 已有手册：/home/yjd/openarm_official/website/static/file/hardware/specification/motor/dm4340.pdf、dm4340p.pdf。
- 原始寄存器：results/mit_diagnosis_20261109/seven_joint_drive_registers.json。
- 本轮映射、原始版本字节及SHA：results/drive_semantics_20261113/audit.json。
- 先前时序结果：docs/ACTION_X5_EFFORT_DIAGNOSIS_20261113.md。

制造商手册引用链指向的Gitee旧协议路径当前无法获取；未用第三方转载替代本机固件证明。已经查到的手册与SDK足以纠正字段误读，不足以填补固件内部定义。
