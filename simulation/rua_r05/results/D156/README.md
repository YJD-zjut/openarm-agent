# D156 [H]｜隔离后读取已经产生的认知复核

科学家开发/执行，监工待独核。0新增模型、0积分。复用现有DuplexSession，不新建调度框架。

## 实际缺口与最小修复

原model_tools在diagnostic直接返回，actor也仅在非diagnostic处理read_review，导致已完成后台结果不可从这个工具读取。原D097第9轮真实wire仅past_view/last_receipt，原后台result.json确已存在。不能据此解释它早期未读的唯一原因，也不重写原13秒迟到与未利用结论。

仅把read_review作为始终可用的既有作业只读入口；schedule_review仍在隔离时不呈现、不受新处理器支持。目录/待定/已有完整或错误结果均保留原状态；读取不启动线程、推理或动作，不建立快照、不对账未知、不改变readonly或保护。

## 本机证据

check.py使用原D097已完成结果原SHA装入完成的Future，实际当前隔离工具集合可见read_review，目录和结果逐对象相同，未实例化Body/model或线程池，unknown/readonly/快照原样。结果不是重新运行复核或向旧Agent补送，source/time与原迟到结论保留。

170项回归164通过6原跳过；新增验证隔离时目录/完成/待定/无引用、重复ID，以及新schedule不被提供/处理。原生成与动作保护无变化。当前只证入口接线，不证在线Agent选择、证据理解、实时中断或恢复收益。

原D097包沿rua_r05/results/D097/raw.tar.xz及review.tar.xz提供，原run路径及wire/结果SHA在audit，不另复制大图。不把所有旧未调用归为接口限制，不据本修复扩展运动权限或重新开放未知执行。
