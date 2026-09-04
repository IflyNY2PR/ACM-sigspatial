# 录制前检查表

## 环境

- [ ] 使用 1920×1080、16:9、30 fps；浏览器缩放 100%。
- [ ] 关闭通知、无关标签页和终端窗口。
- [ ] 最新服务已重启，右上角显示 `Qwen ready · qwen3.8-max`。
- [ ] `python3 scripts/smoke_resilience_workflow.py` 返回 `status: passed`。
- [ ] 点击 Start over，页面回到阶段 1。

## 应用预演

- [ ] 阶段 1 显示 16 网格、540 建筑、土壤、经济和交通数据。
- [ ] 阶段 1 自动 Agent 简报调用 `get_spatial_context`。
- [ ] 阶段 2 显示 56.8 High 和四灾种分数。
- [ ] 阶段 2 自动 Agent 简报调用 `get_multihazard_assessment`。
- [ ] 阶段 3 可选择目标、重点设施和风险容忍度。
- [ ] 阶段 4 显示 Level 3、4 路线、361 人、6 类资源、3 个设施。
- [ ] 结果地图完整显示三处 hub，且 `G1-2` 以 Priority 1 高亮。
- [ ] Route 1–4 颜色、编号、箭头清晰；路线和 hub 均可点击查看详情。
- [ ] Roads、River、Buildings 等图层可独立开关，平移、缩放和复位正常。
- [ ] River Thames、地点名称、比例尺和指北针清晰可见。
- [ ] Explain the plan 调用 `get_response_plan`。
- [ ] List output files 返回 8 个文件。

## 剪辑

- [ ] 成片不超过 180 秒，目标约 165 秒。
- [ ] 保留四次主要按钮点击与对应结果出现。
- [ ] 至少展开一次 Agent 工具轨迹。
- [ ] 地图中明确展示路线、三处 hub 和关键设施。
- [ ] 所有数字与 `facts.json` 一致。
- [ ] 片尾或视频说明加入数据署名。
