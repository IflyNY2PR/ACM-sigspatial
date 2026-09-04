# GridGuard 场景简报

> **空间范围门禁：下列 polygon 是从观测点生成的分析代理，不是实测火场边界或蔓延预测。**

生成时间：2026-09-04T08:15:42+00:00  
事件：`lfb-136884-17082024` — Historical Somerset House fire exposure-screening example

## 空间范围

- 类型：`fire`；状态：`resolved`；来源记录置信度：1.00
- 分析 polygon：0.196 km²；上下文 buffer：2,000 m
- Polygon 来源：`analytical_proxy`；Euclidean 250 m buffer in EPSG:27700 around the LFB-published 50 m rounded incident point.
- 固定 BNG 对齐网格：77 个 500 m × 500 m cell
- 相交 borough：Westminster

## 暴露筛查

- 建筑 footprint：78 个相交，裁剪面积 60,346.1 m²；来源为 OpenStreetMap context snapshot。这里只表示几何暴露，不代表损坏、占用人数或结构风险。
- Land/surface：11 个 feature；来源为 OpenStreetMap context snapshot，不进入综合评分。
- OSM attribution: © OpenStreetMap contributors；数据许可 ODbL 1.0。

主要 land-use 几何重叠：

- `natural:water`：63,783.7 m² (32.5% of incident area)
- `leisure:park`：2,757.8 m² (1.4% of incident area)
- `landuse:religious`：1,904.0 m² (1.0% of incident area)
- `landuse:retail`：892.1 m² (0.5% of incident area)
- `landuse:cemetery`：731.7 m² (0.4% of incident area)

## 社会与交通代理量

共有 2 个 LSOA 与事件 polygon 正面积相交；London geography 覆盖事件面积 69.29%。

- 面积加权人口代理：582.9
- 0–14 岁代理：48.6
- 65 岁以上代理：62.0
- 残障人口代理：75.4
- 无车家庭代理：279.0
- 面积加权 PTAL accessibility index：78.694

以上人口数均是假设 LSOA 内均匀分布的 area-weighted screening proxy，不是实际受影响人数。


## LFB 历史火灾上下文

- 有效窗口：2022-08-17T11:59:27 至 2024-08-17T11:59:27（结束时刻不含）
- 上下文内既往火灾：1,267；分析 polygon 内：14
- 分类：Secondary Fire 674、Primary Fire 593
- 首泵到场时间中位数：274.0 秒

这些是历史出勤记录的描述性计数，不是未来概率、实时火势或因果风险评分。



## LSOA 历史规划背景

- 时间安全窗口：2021–2023，只使用事件年份之前的完整年份
- 上下文相交 LSOA：97
- 百分位阈值提示：80%；它只是透明筛查提示，不是风险等级

- `E01004734` Westminster 018A：完整窗口火灾 112，其中 primary dwelling 4；dwelling 年率 0.788/千人，伦敦百分位 75.6%
- `E01004735` Westminster 018B：完整窗口火灾 90，其中 primary dwelling 7；dwelling 年率 1.155/千人，伦敦百分位 91.6%

这里同时保留原始计数、面积和 Census 2021 人口分母，不生成加权综合分数。


## 人机决策门禁

- 响应地点输入：0；可用于运营建议：0
- 路由状态：`disabled`
- 原因：No verified, open response site with declared capacity is available.

## 警告与限制

- Incident polygon is an analytical proxy, not an observed hazard extent.
- No response sites were supplied; operational shelter/routing recommendations are disabled.
- LSOA historical fire percentiles are descriptive comparisons, not future probabilities or causal risk scores.
- Primary-dwelling-fire rates use Census 2021 population as a stable screening denominator; numerator and denominator years differ.
- Only 69.29% of the incident polygon intersects canonical London geography; estimates exclude the remainder.
- Historical LFB incident frequency is descriptive context, not a predicted probability or a live fire-spread signal.
- LFB incident points use published 50 m rounded coordinates; boundary-edge assignments and short distances are approximate.
- OSM buildings and tagged land/surface features reflect the retrieval-time map, not necessarily the event-date inventory; volunteered-data completeness and tagging are not guaranteed.

- 本结果是研究/规划原型，不可用于真实应急调度。
- 水体不是洪水风险，footprint 不是结构脆弱性，直线距离不是可通行路线。
- 详细字段、图层和 lineage 见 `analysis.gpkg`、`summary.json` 与 `run-manifest.json`。
