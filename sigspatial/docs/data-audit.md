# OASIS 2026 数据完备性审计

审计日期：2026-09-03  
审计范围：当前仓库中的 CSV、XLSX、ZIP、GeoPackage 和 Shapefile，以及 `workflow.png` 所描述的城市应急分析链路。  
结论口径：区分“文件可读”“可用于比赛 MVP”“可支撑真实应急决策”三个层次。

## 结论

**完整系统的数据仍不完备，但提交版的 2021 统计地理、社会脆弱性和伦敦火灾历史 P0 门禁已经通过。** 文件本身健康，现可制作一个有明确限制的 fire-first 静态空间分析 MVP；仍不能支撑“实时火势预测、动态安全疏散、避难所推荐和应急资源调度”等完整声明。

提交版 MVP 可以保留：BNG 对齐可配置网格、数据质量检查、建筑/土地利用暴露、社会脆弱性、公共交通可达性、LFB 历史上下文、路由安全门禁、人工参数确认和证据化输出。只有地点与路网门禁都通过后才生成 prototype route。

P0 进度：

- [x] 补充完整的 2021 LSOA 边界、2011→2021 exact-fit lookup 和 Census 2021 核心脆弱性变量。
- [x] 从 TfL WebCAT 固定 2023 LSOA PTAL 属性；4,994 个代码全量对齐，并验证旧副本数值一致。
- [x] 获取并固定校验 LFB 2018 至 2026-07 的官方事件记录，筛出 153,723 条火灾并生成空间与聚合产品。
- [x] 建立 2018–2025 完整年份、4,994 LSOA 零填充面板；历史场景只读取事件前完整年份，不产生综合风险分数。
- [x] 采用唯一的 `incident.geojson` 输入契约；明确区分观测范围、模型范围、用户范围和 point-buffer 分析代理。
- [x] 生成无需 API key/CDN 的单文件 SVG 交互地图，并用可审计 controller 在分析代理前设置人工批准门禁。
- [ ] 响应地点字段契约与 synthetic fixture 已完成，但仍没有经过主管机构验证的真实地点、容量和开放状态。
- [x] 固定 OSM 建筑/land-surface 快照，完成原始响应、coverage gate、ODbL attribution、几何验证与 manifest；路网来源和语义仍待补齐。

## 已完成的检查

可复现命令：

```bash
python3 scripts/fetch_tfl_ptal.py
python3 scripts/fetch_p0_data.py
python3 scripts/fetch_lfb_data.py
python3 scripts/build_lfb_fire_baseline.py
python3 scripts/fetch_osm_context.py
python3 scripts/build_lfb_fire_scenario.py
python3 scripts/audit_data.py
```

准备脚本下载并校验官方数据，向 `data/external/ons/`、`data/external/tfl/`、`data/external/lfb/` 及可选的 `data/external/osm/` 写入；审计脚本只读。它们共同检查压缩包、XLSX schema、重复副本、几何有效性、CRS、时间范围、标识符覆盖、隐私最小化、路网连通性、来源校验和及 MVP 所需数据。

### 文件健康度

- 9 个 ZIP（含新增 3 个 Census 2021 批量包）均可完整校验，没有损坏成员。
- 分目录的 land-use、LSOA、rail、station、street Shapefile 与总目录中的对应组件逐字节一致，是冗余副本。
- 8 个空间图层均可读取，共检查 517,839 个几何；没有无效、空或缺失几何。
- 新增的 ONS LSOA21 图层含 4,994 个有效 MultiPolygon；与 TfL PTAL 和 Census 标识符逐一对齐。ONS+TfL 共 7 个本地 manifest 文件哈希通过。
- 两份互不重叠的 LFB 事件工作簿含 1,028,973 条出勤记录，日期为 2018-01-01 至 2026-07-31；153,723 个 `IncidentGroup=Fire` ID 全部唯一。
- 火灾派生层的 153,723 个 point 均使用官方 50 m rounded BNG 坐标；153,317 个 point-within-polygon 匹配到 LSOA21。完整邮编、UPRN、USRN 和 exact coordinates 未进入派生层。
- 完整年份面板为 4,994 × 8 = 39,952 行；2018–2025 的 140,749 条 London-LSOA matched fire 逐一守恒。当前 2023–2025 规划视图含 51,723 条 fire，其中 14,244 条为 primary dwelling fire。
- OSM base `2026-09-03T15:34:51Z` 的最小化上下文含 2,076 个 building polygon 与 350 个 tagged land/surface polygon；8 个开放或无法 polygonize 的元素被明确排除，派生几何无 invalid feature。
- 空间数据混用 EPSG:27700 与 EPSG:4326，计算前必须统一到 EPSG:27700，展示时再转 EPSG:4326。
- 当前环境缺少本地 OSTN15 高精度转换网格；启用 PROJ 网络会因无法下载网格而产生无穷坐标。审计脚本强制离线 fallback。生产流水线应固定 PROJ 数据并记录实际转换精度。

> 上面的几何总数不作为论文指标；以脚本逐层输出的 feature count 为准。

### 主要空间图层

| 数据 | 数量 | 结构状态 | 使用判断 |
| --- | ---: | --- | --- |
| London Boroughs | 33 | 完整、有效，EPSG:27700，但 legacy 来源未核验 | 只作旧数据审计；场景 borough 名称改由已验证 TfL 表提供 |
| Buildings | 332,464 | legacy fallback 有效，只有 footprint、面积及少量名称 | OSM 快照不存在时明确降级；只能计算建筑覆盖/暴露，不能推断材料、体积、结构脆弱性或占用人数 |
| Legacy LSOA | 4,719 | 有效，但仅覆盖 Borough 面积的 86.45% | 保留用于来源诊断，不再作为 canonical boundary |
| ONS LSOA21 BGC V5 | 4,994 | 有效，EPSG:27700；与 Borough 相交覆盖 99.93% | canonical geography，可用于 MVP |
| LFB fire incidents | 153,723 | 官方 50 m rounded point，EPSG:27700；153,317 个匹配 LSOA21 | 可作历史出勤上下文；不是火场边界、实时火势或未来概率 |
| OSM buildings (demo contexts) | 2,076 | 原始 Overpass 响应、base timestamp、bbox、ODbL 与 SHA-256 已固定；0 invalid | 只作 retrieval-time footprint 几何筛查；不代表 2024 inventory、占用或结构状态 |
| OSM tagged land/surface | 350 | landuse/leisure/natural/water polygon；0 invalid | 标签可重叠且不保证权威完整性；只作空间上下文 |
| Land use | 30,775 | legacy fallback 有效，18 类，EPSG:4326 | OSM 快照不存在时明确降级；来源日期与许可证未知 |
| Street network | 115,305 条边 | 端点网络为单一连通分量 | 可做几何长度最短路；缺少道路类型、方向、通行限制、速度和步行属性 |
| Rail network | 11,777 | 有效，含 rail/subway/light rail 等 | 可视化可用；缺少运行状态与拓扑语义 |
| Transport points | 21,002 | 主要是 20,279 个 bus stops | 可作为候选交通点，不是避难所 |
| Water bodies | 1,764 | 有效 | 只能表示水体，不能表示洪水概率、深度或危险度 |

### 主要表格

| 数据 | 范围 | 质量判断 |
| --- | --- | --- |
| Crime history + recent | 2010-04 至 2025-03，4,988 个 LSOA | 月份连续、无缺失/负值；不覆盖 City of London 的 6 个 PTAL 区域；近期表新增两个 burglary 子类，合并时需处理 schema drift |
| Demographics | 4,835 个有效 LSOA，主要为 Census 2011，指标最晚到 2014 | 有 2 个空尾行；与现有 4,719 个 LSOA polygon 完全兼容的只是其子集，数据过旧 |
| Housing | 全国 34,753 个 LSOA，至 2023-03 | 伦敦旧版 LSOA 可匹配 4,835 个；`:` 表示不可用/抑制值，不能直接当作字符串或 0；全表约 2.06% 单元为此类缺失 |
| PTAL | TfL WebCAT 2023，4,994 个 LSOA21 | 官方属性快照字段完整，与 ONS/Census 一一匹配；与旧副本 mean_AI 最大绝对差约 1.4e-14、类别差异 0；有 1 个名称拼写错误但代码正确 |
| Census vulnerability | Census 2021，4,994 个 LSOA21 | 年龄、残障和无车家庭的计数/比例无缺失；不预设综合评分或权重 |
| LFB borough-month | 2018-01 至 2026-07，3,399 行 | 总数与 153,723 条火灾逐一守恒；2026 年仅到 7 月 |
| LFB LSOA-year | 2018 至 2026，39,587 行 | 总数与 153,317 条成功空间连接的火灾逐一守恒；边界附近受 50 m rounding 影响 |
| LFB complete-year LSOA panel | 2018 至 2025，39,952 行 | 每年覆盖全部 4,994 个 LSOA，零事件区域显式填 0；支持严格 pre-event time slicing |
| LFB current planning baseline | 2023 至 2025，4,994 行 | 同时保留 raw count、面积/人口分母和经验百分位；80th-percentile flag 只是可调审核提示，不是风险等级 |
| Station daily series | 414 站，2019-01-01 至 2023-12-31，每日连续 | 时间值完整，但坐标不可靠：319 个可按标准化名称与点图层匹配，其中 31 个相差超过 500 m、8 个超过 1 km |
| Sentiment | 2,745 个 LSOA | 覆盖不足；1,131 个单点区域无法计算标准差是预期缺失。来源和抽样机制不明，不应进入核心脆弱性评分 |

### 已运行的观测火灾场景

默认场景采用 LFB record `136884-17082024`，并由 LFB 官方事件页交叉确认是 2024-08-17 Somerset House fire。源数据只给出 rounded point，因此流水线把 250 m buffer 强制标为 `analytical_proxy`，不称为实测火场边界、蔓延预测或疏散警戒线。

`outputs/lfb-136884-17082024/` 已生成：

- 77 个 BNG 对齐的 500 m cell；
- 2 个正面积相交 LSOA、78 个 OSM building footprint 和 11 个 tagged land/surface feature；
- 2022-08-17 至事件时刻之前的两年窗口内，上下文中 1,267 条 prior fire，分析 polygon 内 14 条；
- 面积加权 Census/PTAL screening proxy；
- 2021–2023 三个事件前完整年份的 London-relative LSOA 历史背景；2 km 上下文相交 97 个 LSOA；
- 0 个 response site，路线自动为 `disabled`；
- `analysis.gpkg` 中单列 `historical_lfb_fires`，焦点事件按 ID 和 exclusive event time 排除。
- 单文件 `dashboard.html` 内嵌 97 个 LSOA、1,267 个 prior-fire point、77 个 grid cell 和 78 个 OSM building footprint，无远程运行依赖并显示 OSM attribution；`agent-plan.json` 状态为 `awaiting_human_approval`。

历史出勤数只作描述性背景，不转成 risk probability 或自动综合评分。Controller 对 analytical proxy 的批准范围仅限 exposure screening；它不授权 fire extent、疏散、调度或路线。

### 保留的合成回归场景

`data/scenarios/synthetic-kings-cross-incident.geojson` 明确声明为 synthetic exercise；配套的两个 response-site 也明确声明为 synthetic candidate。`scripts/run_scenario.py` 已生成：

- 18 个与 British National Grid 整公里对齐的 1 km × 1 km cell；
- 12 个与 incident polygon 正面积相交的 LSOA；
- 658 个相交 OSM building footprint 和 89 个 tagged land/surface feature；
- 只作为筛查代理的面积加权 Census 计数与 PTAL；
- 含空间图层的 `analysis.gpkg`、`summary.json`、中文 `report.md`、离线 `dashboard.html` 和逐文件 SHA-256 run manifest。

响应地点门禁结果为 0 个 verified + open + known-capacity site，因此路线输出自动为 `disabled`。这验证了系统会在输入不具备决策条件时停止，而不是把 synthetic point 包装成避难所。

## 统计区版本问题

canonical 路径上的版本风险已经解决；以下问题仍适用于旧数据：

- `demographics.csv` 和现有 LSOA polygon 属于旧统计区体系，二者匹配 4,719/4,835。
- `ptal.csv` 明确使用 `LSOA21CD`，共 4,994 个区域。
- Crime 与 PTAL 共享 4,988 个标识符，另外 6 个都是 City of London；因此 Crime 可视为 2021 空间体系下的 Metropolitan Police 覆盖。
- 旧 polygon 与 Crime、PTAL 分别只能直接匹配 4,541 和 4,547 个区域。
- `sentiment.csv` 没有记录统计区版本；标识符在旧、新体系之间大量复用，不能仅凭编码判断其版本。

**已执行的处理原则：** 以 2021 LSOA 为 canonical geography。`data/external/ons/derived/` 现含完整边界、Census 2021 指标和 ONS 2011→2021 exact-fit lookup。对旧指标保留 `CHGIND` 与不确定性，不能仅做字符串连接；本次伦敦 lookup 有 4,659 个 `U`、313 条 `S` 和 44 条 `M` 关系，无 `X`。

ONS Open Geography Portal 提供权威边界和 lookup，采用 Open Government Licence v3.0；边界还需保留 OS attribution：<https://www.ons.gov.uk/methodology/geography/licences>。完整 URL、获取时间和 SHA-256 见 `data/external/ons/manifest.json`。

## 按功能的数据完备度

| 功能 | 当前状态 | 缺失内容 | 决策 |
| --- | --- | --- | --- |
| 固定网格目标区域 | MVP 完备 | canonical LSOA21 已完整；运行器按 BNG multiples 稳定生成网格，fire demo 为 500 m、synthetic regression 为 1 km | MVP 保留 |
| 土地利用/水体感知 | MVP 完备（上下文） | OSM snapshot 已记录 query bounds、base timestamp、ODbL 与哈希；volunteered tagging 不保证完整 | 快照完整覆盖场景才选用；只作 tagged context，不称权威 land-use inventory |
| 建筑暴露 | MVP 完备（几何） | OSM provenance 已通过；仍缺高度、楼层、材料、用途、占用人数、状态 | 只输出 footprint/面积统计 |
| 社会脆弱性 | MVP 完备 | 已有 2021 年龄、残障、无车家庭；尚无实时人口和健康需求 | 使用可解释字段，不自动合成总分 |
| 公共交通可达性 | 部分完备 | 当前状态、容量、无障碍状态、坐标修正 | PTAL 可用；实时能力后接 TfL API |
| 道路疏散 | 部分完备 | road class、oneway、access、foot、速度与关闭状态 | 仅做“几何路线原型”，不称安全疏散路线 |
| 事件/hazard | fire-first MVP 可用 | 有官方历史 point 和严格 geometry-basis 契约；没有 live perimeter、烟羽、温度或蔓延 feed | 运行 observed historical screening；禁止实时声明 |
| 火灾历史 | MVP 完备 | 2018 至 2026-07 记录、borough-month、LSOA-year 与 2018–2025 完整年份面板已完成；2026 为部分年度 | 事件点只作时空上下文；LSOA 基线只取事件前完整年份，不作概率或 severity inference |
| 其他灾种 | 缺失 | 风暴、洪水深度/速度、地震 hazard/exposure/response 数据 | 推迟到 fire-first MVP 之后 |
| 安全目的地 | 仅有契约 | 缺经官方验证的地点、开放状态、无障碍和容量；synthetic fixture 已明确标注 | 验证前禁止称 shelter，禁止运营路线建议 |
| 应急资源调度 | 缺失 | 车辆、人员、仓库、容量、班次与可用性 | MVP 只接受用户输入的场景约束 |
| 数据 provenance | 核心 MVP 完备 | ONS/Nomis、TfL、LFB、OSM 核心输入已完整；legacy 路网仍无来源 | 不生成综合评分；不让 legacy 路网进入运营路线 |

## 推荐补充数据

### P0：提交版必需

1. **已完成：ONS 2021 LSOA boundary 与 2011→2021 lookup**  
   输出位于 `data/external/ons/derived/`；London 子集使用 EPSG:27700，4,994/4,994 覆盖。

2. **已完成：Census 2021 社会脆弱性变量**  
   采用 Nomis/ONS TS007A、TS038 和 TS045，生成总人口、0–14 岁、65/75/85 岁以上、残障/活动严重受限及无车家庭的计数和比例。官方 bulk 包说明：<https://www.nomisweb.co.uk/census/2021/bulk>。

3. **已完成：LFB 火灾历史**  
   采用 London Datastore 官方 LFB incident records，固定 2018–2023 与 2024-onwards 两个 snapshot 的字节数和 SHA-256；按 `IncidentGroup == Fire` 筛选并最小化地址字段。完整年份面板零填充全部 LSOA，当前 baseline 和历史 time slice 均保留原始计数与分母。许可证为 UK OGL v2：<https://data.london.gov.uk/dataset/london-fire-brigade-incident-records-em8xy>。

4. **已完成：事件范围契约**  
   `schemas/incident.schema.json` 定义 polygon、时间、来源、置信度和 `geometry_basis`；观测 LFB point 只能通过显式 `analytical_proxy` buffer 进入 polygon 分析。

5. **契约完成、真实数据待补：响应地点与容量**  
   `schemas/response-sites.schema.json` 覆盖 `site_id, name, geometry, site_type, verified_as_of, capacity, accessible, opening_status, source_url`。没有官方确认时只称 candidate staging point，不能称 shelter；运行器会关闭路线输出。

6. **已完成：OSM 建筑与 land/surface context**  
   `scripts/fetch_osm_context.py` 只查询两个 demo 范围，保存原始 Overpass JSON、OSM base timestamp `2026-09-03T15:34:51Z`、bbox、派生 GeoPackage 和 SHA-256，并要求 `© OpenStreetMap contributors` / ODbL attribution：<https://www.openstreetmap.org/copyright>。默认与 synthetic 成果均已重跑并通过 coverage/hash gate；不能用该新快照反推旧文件来源。

### P1：显著提升作品质量

- **Environment Agency Risk of Flooding from Surface Water**：包含概率、深度、速度和 hazard 产品，EPSG:27700，Open Government Licence。<https://www.data.gov.uk/dataset/0d6fa1f4-0c82-4c91-8667-a549e8e3ca2d/risk-of-flooding-from-surface-water3>
- **TfL Unified API**：可补充 journey planning、站点设施、当前/计划中断和到离站预测。<https://tfl.gov.uk/info-for/open-data-users/unified-api>
- **带道路标签的当前 OSM London extract**：补充 highway、oneway、access、foot、surface 等；保留 ODbL attribution。

### P2：决赛阶段

- 建筑层数/高度/用途和人口空间分配。
- 经主管机构验证的避难所、关键设施和容量。
- 实际应急资源与服务半径。
- 多灾种扩展、实时变化、路线重规划和用户研究。

## 安全与论文表述边界

- 水体不是洪水风险图；建筑面积不是结构脆弱性；交通站点不是避难所。
- LFB attendance point 不是火场范围；buffer 不是 spread forecast 或 evacuation cordon；历史频次不是未来概率。
- 未带道路规则的最短路只能称为 prototype route。
- Crime 与 sentiment 默认不进入社会脆弱性评分，避免把执法、评论平台和采样偏差转化为资源优先级。
- 每个输出需要同时携带数据版本、时间、空间尺度、缺失率、转换方式和限制。
- 本系统是规划研究原型，不用于真实事件中的生命安全决策。

## 下一数据门禁

进入下一阶段交互界面与路线原型前的数据门禁状态：

- [x] 2021 LSOA London polygon 覆盖完整，并与 PTAL 4,994 个区域对齐。
- [x] TfL PTAL 快照 manifest 与本地值对照门禁通过。
- [x] Census 2021 核心变量连接覆盖率为 100%，且无缺失。
- [x] 已选定唯一 incident GeoJSON 输入方案，并有可复现 synthetic 样例。
- [x] LFB 2018–2026-07 fire subset、LSOA join、聚合守恒、隐私最小化及 manifest 门禁通过。
- [x] LSOA complete-year panel、当前 2023–2025 baseline、pre-event time selector 及 planning manifest 门禁通过。
- [x] observed Somerset House 场景可复现，point buffer 在机器字段与报告中均标为 analytical proxy。
- [x] 离线交互 dashboard 已进入 run manifest；deterministic controller 会在 analytical proxy 未获人工批准时停止。
- [x] 已确定未补齐道路语义前，路由输出必须标记为 `prototype`。
- [x] OSM context 快照已生成，默认场景已重跑并在输出/manifest/dashboard 中保留 attribution。
- [ ] legacy 路网仍不得用于安全路线声明；真实地点、容量和路网语义补齐前保持 routing disabled。

本轮没有覆盖用户提供的原始工作簿；2018–2023 文件经哈希确认后复用，重叠的“至 2024-11”副本不进入流水线。新增最新 2024–2026-07 官方 workbook、LFB metadata、约 55 MB 隐私最小化事件产品、完整年份 LSOA 面板、observed fire fixture、TfL 快照、OSM fetch/coverage gate、可移植 dashboard、HITL controller、确定性 release builder、论文草稿、provenance manifest 和自动化回归测试。
