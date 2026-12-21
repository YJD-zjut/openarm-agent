# [Scientist][H] R04 预览范围回归

a995622，科学家本地Panda环境执行63项测试，原日志见preview-regression.log。包含预览检查是否完整、组合部分回执、实际归档交接、沙箱与旧控制/服务契约回归。测试包含原物理记录读取和合成负控，不等同63次物理实验。S83为另行托管的真实试次。

命令从simulation执行，激活原benchmark解释器与PYTHONPATH后

```bash
python -m unittest r04_handoff_test r04_workspace_test r04_event_test r03re_test r03g2_test r03g_test r03c_test r03d_support_test rua_g2.test_service rua_g2.test_bridge rua_g2.test_load r03g2_close_test
```

R04-05当前组合规划及R04-07嵌套unknown回执修复后增量运行65项通过，见current-regression.log。同上命令另含r04_archive_test，新增搜索边界负控并入r04_workspace_test。该回归在本机原benchmark环境执行，未推断服务器、真机或新自主任务通过。
