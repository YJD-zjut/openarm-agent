# D157 [H]｜合法原始经历到可选Memory的接续

科学家开发/执行；监工独核待办。0新增模型/积分，未创建在线记忆条件/任务成功规则，未训练或自动注入运行中的Agent。

## 已有问题与最小实现

原S023确有主动query_memory但库为空，S022–024均新空库，不能把它们当经验复用试验。现有Memory.record/query已能存取条件化原始记录，本项只补显式离线来源接续，不新建数据库、经验学习器或AEG标签系统。

experience_source.delivered从已结束Panda R05原ledger核源body/end，原两轮wire逐preflight SHA核同、模型响应有效、原call_id及下一轮原生调用/工具回执逐对象相同，才复制实际模型可见的request/feedback。它不读取evaluation目录/成功判据/轨迹真值，不推断工具内容正确、动作真正执行或物理任务成功。失败/unknown原反馈保持，不制作奖励/偏好/负监督。

export只允许显式新输出路径，拒绝覆盖既有文件或写原run；复制来源含原run/turn/call和四请求响应/ledger SHA。条件只记实际源body/tool，不灌scene编号、正确目标坐标或事后结论。研究者复制与原模型决策分开，不宣称Agent自主发现学习价值。知识状态始终raw experience/unverified、适用性/学习资格not established。

## 真实原件验证

check.py选S029原第1轮首surface_point（取样不是挑成功），经原Memory.record和当前真实Session.actor(query_memory)回读。返回同一原记录，body/tool相同、未见payload条件unknown，未访问身体/推理。原run四请求响应/ledger前后SHA不变。example.jsonl为该实际回环原始输出，保留随机记录ID及SHA；脚本再运行会有新的记录ID，源内容/SHA与未验证语义不变。

174项回归168通过6原跳过；新增验证unknown不被提升、条件不匹配/未知、拒覆盖原档、wire变化/调用缺失/未结束来源及非有限反馈写入前拒绝。原pipeline未默认启用，不证明模型自主检索、知识正确性、能力增长、成本收益或训练就绪。

## 使用与边界

在原simulation环境：python -m rua_r05.experience_source <已结束run> --turn <原轮数> --call-id <原原生ID> --out <新的独立journal.jsonl>。可选择把新journal交下一次原有--memory-file入口，但必须新ID明确经验来源、匹配实验条件并留出测试，不自动执行/开始新实验。本次只做零步回环，S029原输入/记忆/成绩均不改。

当前解析仅已有Panda ledger格式，不给其他本体新增动作限制；OpenArm来源适配未实现，不能冒称跨本体经验通用。高质量条件知识和监督资格仍需独立物理证据及范围审核；本项只解决合法原始反馈能够进入既有可选记忆的数据接线。
