# MagNet Dst 标签窗口绑定

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

主协议 SHA-256 `870718df4b0abcfb2fcce196863245ed4911918944ddab134efaf2bfffb703ba`。本技术说明于预测和误差计算前记录。

原文 §4.4 说明，小时 Dst 标签键 `h` 汇总 `h+30s` 到 `h+1h+30s` 的逐分钟观测。固定训练观测关闭时刻为 `2000-01-01T00:00:00Z`。`1999-12-31T22:00:00Z` 起报的目标标签键是当日 `23:00`，其底层标签窗关闭于次日 `00:00:30`，依主协议必须剔除这一条计划训练起报。留出仍按 `t+1h` 的原始 Dst 键评分，最后目标的底层分钟窗仍严格落在 `test_a` 原始范围内。过去 6 小时特征按原始 RTSW 分钟键 `[t-6h,t)` 构成，最后允许键为 `t-1min`。观测键是历史回放的代理时钟。 [MagNet 原文 §4.4](https://doi.org/10.1029/2023SW003514)
