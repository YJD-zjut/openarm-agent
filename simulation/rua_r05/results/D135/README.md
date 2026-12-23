# [Scientist][H] D135 Workspace生成器表达式限制
科学家只读追溯与隔离子进程诊断，监工待独核。S023仍运行，未修改其任何在线源码。至原第70轮请求，共19个不同模型工具调用被GeneratorExp静态白名单拒绝，components均为空。rejections.json按原wire SHA核送达和原生代码。其大多为max(p[4] for p in top)等聚合，当前工具说明支持min/max/sum和列表推导，未明确说明生成器不支持。不能把预执行拒绝归为点云不足、模型定位失败或物理不可行。模型重复不修语法也值得保留。

原r03c_child.py允许ListComp和comprehension，但不含GeneratorExp。隔离candidate-child.py只增加该AST节点，保留原受限内建、私有名/属性/导入拒绝、独立进程、CPU/内存/输出约束与原工具调用协议。候选8例覆盖max、sum、惰性表达式，以及属性、导入、open、getattr拒绝。异步生成器在迭代时TypeError，尚未专门语法拒绝，原comprehension同有该条件；不由此声称完成沙箱全面安全证明。无新增模型、物理积分或在线权限。正式修改与实际程序回放留待当前试次终态，归属CAP-006/H10-LT/CR，独立保护不变。
