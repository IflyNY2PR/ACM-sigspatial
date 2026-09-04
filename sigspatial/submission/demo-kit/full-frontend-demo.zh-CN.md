# GridGuard 完整前端演示案例

本案例在前端依次演示全部四阶段功能：空间感知、多灾害评估、人类决策、响应预案。总操作时间约 2 分钟。

## 一、进入页面

1. 打开 <http://127.0.0.1:8765>。
2. 右上角应显示 `Qwen ready · qwen3.8-max`。
3. 如果页面保留了上次结果，点击 **Start over**。
4. 页面顶部显示 `Somerset House · Multi-hazard plan`，并列出 fire、flood、earthquake、storm。

## 二、阶段 1：准备区域数据

点击 **1 · Prepare area data**。

完成后核对：

| 项目 | 结果 |
| --- | ---: |
| 目标区域 | 1 km × 1 km |
| 250 m 网格 | 16 个 |
| 建筑 | 540 个 |
| 建筑面积 | 316,904.1 m² |
| 估算建筑体积 | 3,334,681.6 m³ |
| 材料分组 | 5 类 |
| 土壤 | 4 类，承载力 148–195 kPa |
| 人口估计 | 3,538.4 |
| 典型住房价值 | 约 £1.33M |
| TfL 可达性指数 | 78.7 |
| 路网 | 1,609 段 |
| 周边 2 km 历史火灾 | 1,047 起 |

来源标签会显示公开数据、本地输入和演练输入。

## 三、阶段 2：运行多灾害评估

点击 **2 · Run the assessment**。

预期结果：

| 指标 | 结果 |
| --- | ---: |
| 综合区域分数 | 56.8 · High |
| 火灾均值 | 51.0 |
| 洪涝均值 | 59.4 |
| 地震均值 | 47.5 |
| 风暴均值 | 55.9 |
| 物理脆弱性均值 | 54.0 |
| 社会脆弱性均值 | 49.9 |
| 疏散困难均值 | 53.7 |
| 救援可达性缺口均值 | 45.8 |

页面会突出显示第一优先单元。Qwen 随后调用 `get_spatial_context` 与 `get_multihazard_assessment`，生成一段非专业人士也能理解的简报。展开 **Data read by the agent** 可以看到工具返回的原始结构化结果。

## 四、阶段 3：设置人类决策

按以下值填写：

- **Main goal**：`Protect people first`
- **Priority place**：`Somerset House`
- **Planning style**：`Balanced`
- **Decision maker**：`Demo Reviewer`
- **Plan note**：`Protect visitors first and keep access to Somerset House clear.`

勾选 **Apply these choices to the response plan**，然后点击 **3 · Confirm parameters**。

页面会显示三枚选择标签，并启用阶段 4。

## 五、阶段 4：生成响应预案

点击 **4 · Generate outputs**。

预期结果：

- 响应等级：**Level 3**；
- 优先单元：`G1-2`；
- 路线：4 条；
- 演练分配人数：361；
- 资源：6 类；
- 关键设施：3 个；
- 输出文件：8 个。

容量约束会把四个优先单元分配到三个 hub：

| 起点单元 | Hub | 人数 | 路网距离 |
| --- | --- | ---: | ---: |
| G1-2 | North assembly hub | 91 | 427.5 m |
| G3-1 | North assembly hub | 93 | 811.0 m |
| G1-1 | East assembly hub | 98 | 1,250.5 m |
| G2-2 | South assembly hub | 79 | 835.2 m |

Qwen 随后调用 `get_response_plan` 与 `list_evidence_artifacts`，生成最终简报。

## 六、演示结果地图

点击 **Interactive map**：

1. 依次切换 Combined、Fire、Flood、Earthquake、Storm、People；
2. 指出金色高亮的 Priority 1 网格 `G1-2`，点击其他网格查看六项分数和人口估计；
3. 指出蓝、粉、黄、绿四条编号路线及方向箭头，点击 Route 3 展示 98 人、1,250.5 m 和 East hub；
4. 点击 North hub，展示 184 人已分配、210 容量和 26 个剩余位置；
5. 分别关闭再打开 Buildings 和 Roads，说明结果层与空间背景可以独立控制；
6. 使用 `+` 放大后拖动地图，再点击 `↺` 恢复完整范围；
7. 指出 River Thames、比例尺、指北针、地点名称和持续显示的三处关键设施名称；
8. 展示右侧 Level 3 行动、hub 分配和资源库存使用量。

## 七、演示 Agent 的自由问答

回到主页面，可以依次点击：

1. **Explain the area**；
2. **Explain the risks**；
3. **Explain the plan**；
4. **List output files**。

也可以输入：

```text
Why did GridGuard choose Level 3, and how did the North hub capacity change the route assignments?
```

## 八、输出文件

| 文件 | 内容 |
| --- | --- |
| `dashboard.html` | 交互式结果地图 |
| `action-guide.md` | 当前等级、行动、路线和保护清单 |
| `response-plan.json` | 四级规则、路线、容量、资源与设施 |
| `workflow-result.json` | 四阶段完整结果 |
| `vulnerability-grid.geojson` | 16 单元综合画像 |
| `response-routes.geojson` | 4 条路网路线 |
| `analysis.gpkg` | 10 个 GIS 图层 |
| `run-manifest.json` | 输入输出文件大小与 SHA-256 |

完整操作说明见 [前端操作手册](operator-guide.zh-CN.md)。
