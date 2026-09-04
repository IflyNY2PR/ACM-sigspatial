# OASIS 2026 submission checklist

状态日期：2026-09-04（Asia/Shanghai）。

## 必须由参赛者完成

- [ ] 填写 `submission/paper.md` 的作者、单位、通讯邮箱和团队名称。
- [ ] 登录官方页面核对论文模板、页数、匿名规则、文件命名和精确截止时间。
- [ ] 把 Markdown 草稿迁移到官方模板并完成排版。
- [ ] 使用自己的新 workspace key 启动最终演示环境。
- [ ] 录制并上传不超过 3 分钟的最终视频。
- [ ] 在提交前保存投稿确认页或邮件回执。

## 完整工作流

- [x] 1 km × 1 km 目标区和 16 个 250 m 网格。
- [x] 数据检索、清洗和来源角色标记。
- [x] 土壤容量/质地、建筑面积/体积/材料、社会/经济/交通。
- [x] 火灾、洪涝、地震、风暴四类物理评分。
- [x] 社会脆弱性、疏散困难和救援可达性缺口。
- [x] 多灾害综合画像和前 4 个优先网格。
- [x] HITL 主目标、重点设施、风险容忍度、决策人和备注。
- [x] 人类目标改变优先单元与路线起点。
- [x] 风险容忍度改变响应等级与加权路径成本。
- [x] Level 1–4 完整行动指南。
- [x] 4 条路径、开放/无障碍/容量约束和三处 hub 分配。
- [x] 6 类资源库存约束和 3 个关键设施保护清单。
- [x] 可切换灾种的 SVG 交互地图。
- [x] 8 个结果文件和输入输出 SHA-256。

## Agent 与前后端

- [x] Qwen3.8-Max OpenAI-compatible 后端连接。
- [x] `get_spatial_context`、`get_multihazard_assessment`、`get_response_plan` 三个完整流程工具。
- [x] Agent 自动生成阶段 1、2、4 简报并显示工具轨迹。
- [x] 四阶段会话状态和顺序门禁。
- [x] 会话专属输出 URL。
- [x] 静态前端无 API key、provider URL 或 Authorization header。
- [ ] 用最终 Qwen key 执行 `python3 scripts/smoke_resilience_workflow.py` 并保存结果。

## 固定案例事实

- [x] 540 个建筑，316,904.1 m² 建筑面积，3,334,681.6 m³ 估算体积。
- [x] 人口估计 3,538.4；路网 1,609 段；周边 2 km 历史火灾 1,047 起。
- [x] 火灾 51.0、洪涝 59.4、地震 47.5、风暴 55.9。
- [x] 综合分 56.8，风险等级 High。
- [x] People + Somerset House + Balanced 产生 decision score 59.0、Level 3。
- [x] 4 条路线分配 361 人，North/East/South 三个 hub 均被使用。
- [x] North 容量 210，分配 184，剩余 26。

## 自动验收

- [x] `make resilience-demo frontend-check test` 通过。
- [x] 59 项测试全部通过，其中包括 4 项真实 HTTP 接口测试和完整四阶段工作流测试。
- [x] JavaScriptCore 语法检查通过。
- [x] 本地 HTTP 四阶段和 5 个结果链接返回 200。
- [x] GeoPackage 含 10 个命名图层；GeoJSON 含 16 个网格和 4 条路线。
- [x] `dist/gridguard-oasis-2026-source.zip` 已包含新引擎、场景、测试和完整示例输出。
- [ ] 在最终浏览器环境做一次 1920×1080 和移动端视觉巡视。

## 视频录制建议

1. 阶段 1 展示空间数据与 Agent 工具；
2. 阶段 2 展示四灾种及综合画像；
3. 阶段 3 明确点击三类人类决策；
4. 阶段 4 展示 Level 3、4 条路线、361 人、6 类资源和 3 个设施；
5. 打开地图切换灾种、点击网格；
6. 回到 Agent 展示 `get_response_plan` 和 8 个文件。

详细顺序见 `docs/full-frontend-demo.zh-CN.md`。
