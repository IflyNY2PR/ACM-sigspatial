# GridGuard 最新录制素材包

本包用于你自行制作最长 3 分钟的 OASIS 2026 演示视频，不生成或打包视频、音频和字幕。

推荐成片：**2:45、1920×1080、30 fps、16:9**。

## 最快制作路径

1. 按 `recording-checklist.md` 启动最新 GridGuard。
2. 先执行 `python3 scripts/smoke_resilience_workflow.py` 验证 Qwen 与四个核心工具。
3. 按 `shot-list.md` 录制 8 个镜头。
4. 使用 `narration.en.md` 录英文旁白；`narration.zh-CN.md` 是中文对照。
5. 用 `facts.json` 核对所有数字，用 `prompts.json` 复制现场问题。
6. 片尾或视频说明采用 `credits-and-attribution.md`。
7. 按 `final-qa.md` 检查总时长和功能覆盖。

## 本包内容

- `assets/system-workflow.png`：目标四阶段工作流图；
- `evidence/dashboard.html`：最新交互结果地图；
- `evidence/workflow-result.json`：四阶段完整结果；
- `evidence/response-plan.json`：等级、路线、资源和设施；
- `evidence/action-guide.md`：Level 1–4 行动指南；
- `evidence/vulnerability-grid.geojson`：16 个评估单元；
- `evidence/response-routes.geojson`：4 条路径；
- `evidence/run-manifest.json`：输入输出指纹；
- 三份中文操作与验收文档；
- 分镜、旁白、提示词、事实表、署名和 QA 清单。

运行下列命令可刷新证据副本、manifest 和 ZIP：

```bash
python3 scripts/build_demo_kit.py
```

输出为 `dist/gridguard-demo-kit.zip`。
