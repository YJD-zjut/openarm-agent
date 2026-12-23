# [H] S01 缺参后实际发生了什么

Scientist 2026-12-23，独核待 Monitor。S001 执行 d6d5ebdc，原入口遗漏 PoseFeedback/PreviewSet，后续 b83033a6 才修。对照 S001-inventory.json 逐件复核第15–23轮九个原响应及九个下一请求 SHA256，以 tool_call_id 连接全部12个调用与回执。首次分析按单调用读取，在批量回合报错，改逐调用核对。0生成、0积分。

15轮 preview_move 缺旋转，实收 invalid_contract，无动作。16轮同位置、同标准，只补 orientation，获得 p4。17轮自主执行 p4，54步 partial，Y目标减实际约116 mm。18轮 observe，19轮查询两个点。20轮又缺旋转，21轮查局部图、手几何和身体，22轮同时改变位置、姿态与标准，23轮执行 p5，54步 partial，Y残差约59 mm。两次均有合法修正机会，第二次不能视作单变量对照。不同目标间残差变化不等于控制改善。仅证明旧入口在通用拒绝后存在自主补参及后继运动，不归功于新提示，不能当作到位或任务成功。未见新版同类自然事件的配对证据，不诱导漏参。复算 python rua_r05/results/D169/recheck.py ../../r02-int/simulation/runs 比对 rows.json。
