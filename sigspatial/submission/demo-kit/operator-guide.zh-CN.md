# GridGuard 完整前端操作手册

GridGuard 把伦敦区域数据、四类灾害情景和人类决策合并成一份可查看、可下载的响应预案。固定演示案例覆盖工作流图中的全部功能。

## 1. 启动服务

在终端执行：

```bash
cd /Users/goffy/Desktop/sigspatial
export GRIDGUARD_PROVIDER=qwen
export QWEN_API_KEY="你的新 workspace key"
export QWEN_BASE_URL="https://你的WORKSPACE_ID.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
export QWEN_MODEL="qwen3.8-max"
python3 app/server.py
```

打开 <http://127.0.0.1:8765>。右上角显示 `Qwen ready · qwen3.8-max` 后，Agent 的自动简报和自由问答即可使用。区域计算、评估和预案生成由本地后端完成。

## 2. 页面结构

### 顶部案例卡

案例为 Somerset House 周边 1 km × 1 km 区域，共 16 个 250 m 网格。右侧四个数字会随流程填入：建筑、人口、历史火灾和综合区域分数。

### 四阶段进度

- **Start**：从这一阶段开始；
- **Ready**：前置步骤已完成，可以点击；
- **Waiting**：等待前一步；
- **Done**：该阶段完成。

### 左侧计算区

- 阶段 1 准备空间数据；
- 阶段 2 计算多灾害和社会脆弱性；
- GridGuard Agent 解释当前会话的结构化结果。

### 右侧决策区

- 阶段 3 输入人类目标；
- 阶段 4 生成等级、路线、资源和结果文件。

## 3. 阶段 1：空间感知

点击 **1 · Prepare area data**。后端会：

1. 创建 1 km × 1 km 目标区域；
2. 划分 16 个 250 m × 250 m 网格；
3. 读取并裁剪 LFB 历史火灾、OSM 建筑和地表、ONS 人口、TfL 公交可达性、住房价值和伦敦路网；
4. 加入土壤容量、质地和渗透率演练图层；
5. 计算建筑面积、估算体积和材料分组；
6. 执行时间、范围、几何、缺失值和重复事件检查。

页面显示 8 个结果块及来源标签。蓝色 Data 表示公开数据，紫色 Local 表示固定案例输入，黄色 Exercise 表示演练条件。

## 4. 阶段 2：工具调用与脆弱性评估

点击 **2 · Run the assessment**。后端对每个网格计算：

- 火灾分数；
- 洪涝分数；
- 地震分数；
- 风暴分数；
- 物理脆弱性；
- 社会脆弱性；
- 疏散困难；
- 救援可达性缺口；
- 多灾害综合分数和等级。

页面显示区域总分、最高优先单元、四灾种均值和四类综合因素。Agent 自动读取阶段 1 和阶段 2 结果并给出简报。

## 5. 阶段 3：人机协同

### Main goal

- **Protect people first**：人口、社会脆弱性和疏散困难权重更高；
- **Protect cultural assets**：火灾、经济暴露和重点设施附近单元权重更高；
- **Keep access routes open**：疏散困难、救援盲区、洪涝和风暴权重更高。

### Priority place

选择 Somerset House、Strand public access corridor 或 Victoria Embankment access corridor。所选对象排在设施保护清单首位，并影响网格优先级。

### Planning style

- **Cautious**：更早进入高响应等级，路径更强地避开高分网格；
- **Balanced**：在距离和风险之间平衡；
- **Rapid**：更重视较短的可用路径。

输入 Decision maker 和 Plan note，勾选 Apply，然后点击 **3 · Confirm parameters**。本次会话会保存完整决策。

## 6. 阶段 4：应急预案

点击 **4 · Generate outputs**。后端会：

1. 根据人类目标重新排序 16 个网格；
2. 按 Planning style 的阈值选择 Level 1–4；
3. 把街道转换为路网图；
4. 按路段距离和经过网格的风险计算路径；
5. 检查 hub 剩余容量并分配人数；
6. 把 6 类资源分配给前 4 个优先网格；
7. 生成 3 个关键设施的保护动作；
8. 写出交互地图、报告、JSON、GeoJSON、GeoPackage 和清单。

结果卡显示响应等级、路线数、分配人数、资源类型数和受保护设施数。

## 7. 结果地图操作

点击 **Interactive map**：

- 顶部按钮切换 Combined、Fire、Flood、Earthquake、Storm、People；
- Roads、River、Buildings、Routes、Hubs、Assets、Names 可分别显示或隐藏；
- 地图直接标出 `G1-1` 等网格编号，并用金色边界标记 Priority 1；
- 蓝、粉、黄、绿分别表示 Route 1–4，箭头表示行进方向；点击路线可查看人数、距离、目标 hub 和路径风险；
- 点击绿色 hub 可查看容量、已分配人数和剩余位置；
- 关键设施名称持续显示，点击琥珀色菱形可查看保护动作；
- 点击建筑可查看名称、材料、占地和估算体积；
- 拖动地图进行平移，滚轮或 `+ / −` 缩放，`↺` 恢复完整范围；
- 左下角为动态比例尺，左上角为指北针；道路、River Thames 和主要地点提供伦敦空间参照；
- 图例给出 Low、Moderate、High、Very high 的明确分数区间；
- 右侧列出当前等级行动、hub 分配和资源使用量。

## 8. Agent 操作

四个快捷问题对应三种新工具和输出索引：

| 按钮 | Agent 工具 | 用途 |
| --- | --- | --- |
| Explain the area | `get_spatial_context` | 解释土壤、建筑、人口、经济和交通 |
| Explain the risks | `get_multihazard_assessment` | 解释四灾种、综合分和优先单元 |
| Explain the plan | `get_response_plan` | 解释等级、路线、hub、资源和设施 |
| List output files | `list_evidence_artifacts` | 返回当前会话的 8 个文件和 SHA-256 |

也可以在输入框提问。回答下方的 **Data read by the agent** 可展开查看确切工具数据。

## 9. 重新运行另一种决策

点击 **Start over**，然后重新完成阶段 1 和阶段 2。在阶段 3 改变 Main goal、Priority place 或 Planning style，再生成预案。可比较优先单元、响应等级、路线距离和资源配置的变化。

## 10. 完整演示值

使用 `Protect people first + Somerset House + Balanced` 时，固定案例预期生成 Level 3、4 条路线、361 人分配、6 类资源、3 个关键设施和 8 个文件。逐项录屏顺序见 [完整前端演示案例](full-frontend-demo.zh-CN.md)。
