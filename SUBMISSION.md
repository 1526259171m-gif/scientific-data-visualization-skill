# 科研数据可视化 Skill —— 提交说明

## 好任务：这道题解决什么真实问题，为什么值得做

科研数据可视化不是"画张图"，而是从原始数据表到可投稿图件的一条完整链条：确认数据
口径（缺失、异常、重复如何处理）→ 判断统计假设 → 选择图型 → 决定视觉编码（位置、
长度、颜色、形状、分面）→ 补标注与图注 → 按目标期刊/报告导出。链条上任何一环出错，
图看起来依然"漂亮"，结论却可能已被改变。

现有 Agent 与工具的典型失败高度集中在：图型与数据结构不匹配（无序分类画饼图、时间
序列画并列柱）、坐标轴处理不当（截断基线、对数轴当线性轴）、编码不可读（配色在灰度
打印或色觉障碍读者眼中无法区分）、标注缺失（无单位、误差线不写清是标准差/标准误/
置信区间）、导出不可用（分辨率不足、字体未嵌入、中文乱码、尺寸不符栏宽）、过程不可
复核（清洗与统计口径无记录，换台机器重跑得到另一张图）。

这些失败高频、可检查、可复现，恰好可以做成一个能被 Agent 稳定调用的 Skill，形成
独立、可核验的新增价值。本作品聚焦图表选择、编码、标注、可读性与发表级导出，不做
实验设计、统计方法创新或图像后期美化。

## 好作品：方案怎么用，关键流程、输入输出与适用条件

交付的是一个可被 Agent 加载的 Skill（`SKILL.md` + 脚本/模板/示例），围绕一条可复跑
的流水线：

1. **读案例与数据字典** —— 从 `/input/case.json`、`/input/task.md` 提取 case_id、
   output_contract、字段语义、单位、缺失编码与任务要求。
2. **数据质量审计** —— `vizkit.audit_dataframe` 报告缺失、重复、IQR 异常值、基数；
   `vizkit.detect_column_kinds` 判型（连续/分类/时间/ID）。只报告，不静默修改。
3. **显式清洗** —— 每步规则写进 `cleaning_rules`，异常默认标记不删。
4. **统计（先验假设）** —— `vizkit.group_comparison` 自动做 Shapiro-Wilk 与 Levene，
   按结果选择 t/Welch/Mann-Whitney/ANOVA/Kruskal-Wallis，报告统计量、p 值与假设结论。
5. **选图** —— `vizkit.recommend_chart` 按「数据类型 × 分析目的」给出推荐、理由与
   禁止项（饼图/截断基线/无序连线/rainbow 等）。
6. **编码与标注** —— Okabe-Ito 色盲友好色板 + 灰度可辨检查；误差线口径（SD/SE/CI）；
   显著性星标 + 检验与 p；单位、图例、样本量 n、面板编号。
7. **发表级导出** —— `vizkit.save_figure` 输出矢量 PDF/SVG（字体嵌入，`pdf.fonttype=42`）
   与 ≥300 dpi PNG，画布宽匹配单栏（≈89 mm）/双栏（≈183 mm），最小字号 ≥7 pt，
   中文用 `set_cjk_font` 或改英文标签。
8. **可复核结果** —— `vizkit.assemble_result` + `write_result_json` 产出含 case_id、
   status、sources、uncertainty、change_records 与全部 output_contract 字段的
   `result.json`，并保留 `data_quality.json`、`statistics.json`、脚本与 `run.log`。

**输入**：`/input/case.json`、`/input/task.md`、数据文件（CSV/TSV 或 SQLite，可含
数据字典/原论文 PDF）。
**输出**：`/app/output/` 下的图件（矢量 + 300 dpi 位图）、`result.json`、
`data_quality.json`、`statistics.json`、绘图脚本、`run.log`。

**适用条件**：连续/分类/时间序列/多变量科研数据；比较、分布、相关、趋势、构成等
目的；表格式输入。**不适用**：图像/3D 体数据后期美化、实验设计、统计方法创新、
需要交互式 GUI 的场景。

**入口**：`scripts/pipeline.py` 提供端到端骨架；`scripts/vizkit.py` 是纯函数式工具库
（仅依赖 numpy/pandas/matplotlib/scipy）。调用方式与最小示例见
`examples/example_usage.md` 与 `SKILL.md` 第六节。

## 好效果：有无对比，效果如何

评分以平台 3 个固定案例（UCI Concrete 1030 / Iris 150 / Wine 178，含 SQLite）上
"基础 Agent vs 加载本 Skill 的 Agent"的对照为准，此处只陈述本 Skill 相对通用
"直接画图"做法带来的可验证增益，不预填平台分数：

- **质量增益**：把散落在提示词里的最佳实践固化为**可执行的硬规则与函数**，使图型
  选择、编码、误差线口径、显著性标注、导出规格从"凭感觉"变成"按规则"，减少图型
  错配、基线截断、配色不可读、误差线口径不清等系统性错误。
- **效率增益**：提供 `vizkit` 工具库与 `pipeline` 骨架，Agent 不再从零写 rcParams、
  色板、统计检验、导出逻辑，减少重画与格式试错；自动产出 `data_quality` /
  `statistics` / `result.json`，省去人工整理。
- **增益可验证**：每个数字、图注与统计块都由源数据重算；`verify_figure_values` 做
  自洽检查；脚本可复跑、随机种子固定，支持他人独立复算与逐元素核对。

上述增益的证据落在：`SKILL.md` 的硬规则与决策表、`scripts/vizkit.py` 的可运行实现、
`examples/example_usage.md` 的调用示例，以及运行时在三个固定案例上实际生成的图件与
`result.json`。
