# S9-C P33 单回合边界复验

仅在独立工作树运行。保持原生 chat template、原权重、eager FP16、greedy、工具、预算和保护。CPU 部署前运行 bash boundary.sh；物理 GPU3 获分配后用 CUDA_VISIBLE_DEVICES=3 bash s9c.sh agent。旧桌面包 run.sh 固定指向旧版本，不用于该复验。

过去 raw 使用 skip_special_tokens，不能从旧文本推定实际生成了哪些特殊 token。原模型默认 EOS 248044，原生模板回合末尾 248046。新增对原生单 token 结束标记的完整性自检。generate 显式合并原 EOS、tokenizer EOS、工具闭合、角色开始与伪工具回复的停止 ID，遇到意外角色或未闭合即隔离。只解析完整的本轮输出，不会从拼接响应截取再执行。通过工具名和参数解析后仍由 study 的 JSON Schema 和 Panda 当前状态验证授权，后续调用必须另起一次生成。原始 token_ids、raw_with_special、stop、boundaries、template 及用量在响应中。工具错误进入下一轮真实反馈。停止边界不保证模型选框正确。

测试用例含台式机实际失败响应的工具片段以及按服务器提供信息重建的结构用例，非服务器原始文件。对照旧版 92771ed86c1a6ec24f777331b9dbb1a8ee055924，记录完整请求数、生成边界、无效工具、实际动作、独立评价及成本。一次通过不能推断跨初态可靠性。没有训练或新硬件授权。
