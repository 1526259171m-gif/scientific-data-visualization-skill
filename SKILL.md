---
name: scientific-data-visualization
description: >
  用于科研数据可视化任务的完整流程 Skill。当需要把一份科研数据表做成可投稿图件，
  或需要完成数据清洗、描述/推断统计、图表类型选择、视觉编码、统计标注、图注生成、
  发表级导出（矢量 PDF/SVG + 300 dpi PNG、字体嵌入）以及可复核的 result.json 时使用。
  覆盖连续/分类/时间序列/多变量数据与比较、分布、相关、趋势、构成等分析目的；
  包含色盲友好与灰度可辨配色、基线不截断、误差线口径（SD/SE/CI）、显著性标记规则。
  禁止只给"建议用柱状图"的文字——必须交付真实图件、绘图脚本与独立可读的图注，
  并保留从源数据到成图可被他人复跑的完整证据链。
---

# 科研数据可视化 Skill

本 Skill 把"从原始数据表到可投稿图件"做成一条可复跑、可复核的流水线。判断做对
的标准不是画了多少张图、写了多少行代码，而是：**图上每个视觉元素都与源数据一一
对应；交付的图不经二次修补即可进入投稿/正式报告；从数据到成图的过程他人能按记录
重跑。**

本 Skill 不负责实验设计、统计方法创新、论文写作或图像后期美化。

## 一、输入与输出约定（运行时契约）

- 输入位于 `/input/`：`case.json`（含 `case_id`、`output_contract`、数据文件路径与
  数据字典）、`task.md`（本案例要回答的问题、要画的图）、数据文件（CSV/TSV 或
  SQLite）。若提供论文 PDF，PDF 解析得到的是原始 PDF 而非预提取答案层，**必须读真实
  文件，不得按标签猜内容**。
- 工作目录 `/app/work/`；最终结果与可编辑产物写入 `/app/output/`。
- 必须产出 `/app/output/result.json`：包含 `case_id` 与输入 `output_contract` 要求的
  全部字段，以及诚实的状态（status）、来源（sources）、不确定性（uncertainty）、
  变更记录（change_records）。
- 可复用脚本随本 Skill 提供（`vizkit.py`、`pipeline.py`、`requirements.txt`）。安装
  位置通常是 `/skills/weekly-skill/scripts/`，也保留在 `/app/submission/scripts/`。
  先用下面命令定位并复制到工作目录（两条路径任一命中即可）：

```bash
SD=$(find /skills /app -name vizkit.py -not -path '*/__pycache__/*' 2>/dev/null | head -1 | xargs dirname)
echo "scripts at: $SD"
mkdir -p /app/work && cp "$SD"/*.py /app/work/
```

## 二、首选执行路径：先跑端到端自动入口（autopilot），再按任务补强

`pipeline.py` 是**一键入口**，能自动完成第 0–10 步全部工作：

```bash
python3 /app/work/pipeline.py --case /input/case.json --task /input/task.md \
    --out /app/output
```

（不传 `--data` 时它会自动扫描 `/input` 找 CSV/TSV/SQLite；SQLite 多表自动选主表并
记录。）它按 `task.md` 关键词解析分析目的（比较/相关/回归/分布/趋势/构成），生成对应
图件 + 相关系数热图补充证据，导出 PDF/PNG(≥300dpi)，并写好 `result.json`、
`data_quality.json`、`statistics.json`、`data_cleaned.csv`、`run.log` 与脚本副本。

跑完后**必须复核**：读 `result.json` 与图注，确认与 `task.md` 要求一致；若任务要求了
自动流程没覆盖的图（例如特定的分组柱状图、特定两列的组合），再用下方配方手动补图，
并把新图并入 `result.json` 的 `figures`。**不要跳过自动入口自己从零写代码**——它把
清洗、假设检验、选图、标注、导出、契约回填一次性做对，人工只做增量。

## 三、硬规则（不可违反）

1. **先读数据字典、字段语义与约束，再动数据。** 单位、缺失编码（如 -999/NA）、
   分类含义必须来自 case 数据字典或原论文，不得臆造。
2. **不静默修改数据。** 缺失、异常、重复、类型混杂、查询失败、无法解释的结果必须
   显式记录在 `data_quality` / `cleaning_rules` / `uncertainty` 中，并说明处理规则。
3. **图型必须匹配数据结构与分析目的。** 无序分类比较不得画饼图；时间序列不得画
   并列柱；基线（柱/条形图的 y=0）不得截断；对数轴必须显式标注为对数。
4. **每个数值、坐标轴类型与刻度、单位、图例与系列对应、误差线含义、显著性标记、
   色标范围都必须与源数据一致。** 误差线必须写清是标准差 SD、标准误 SE 还是置信
   区间 CI（默认：比较均值用 95% CI 或 SE，描述数据离散用 SD）。
5. **配色色盲友好且灰度可辨**：分类用 Okabe-Ito 色板，连续用 perceptually uniform
   的 viridis/cividis/magma，不得用 rainbow/jet；必要时用形状/明度二次编码。
6. **图注必须独立于正文可读**：写清画了什么、样本量 n、单位、误差线口径、所用统计
   检验与 p 值、来源文件。坐标轴必须有标目与单位。
7. **导出必须发表级**：至少一份矢量（PDF 或 SVG，字体嵌入）和一份 ≥300 dpi 的
   PNG；画布宽匹配目标栏宽（单栏约 89 mm / 3.5 in，双栏约 183 mm / 7.2 in）；最小
   字号 ≥7 pt。中文/特殊符号要么用可用的 CJK 字体，要么改用英文标签，避免乱码。
8. **交付绘图脚本 + 图注 + 数据**，而不是一句"建议用柱状图"。脚本必须能被重跑。
9. **不编造数据、软件状态或分数。** 缺少依赖/文件/权限时如实说明并降级处理。

## 四、执行流程（按顺序，每步都保留证据）

> 若用第二节的自动入口，以下步骤已由 `pipeline.py` 完成；此节是它背后的规则，也是
> 手动补强/复核时的依据。

### 0. 读案例
- 读 `/input/case.json` 与 `/input/task.md`，提取：`case_id`、`output_contract` 要求
  的字段、数据文件路径、数据字典、任务要回答的问题与要求的图。
- 读数据字典/字段语义：每列的类型、单位、缺失编码、分类含义。

### 1. 加载数据
- CSV/TSV 用 pandas；SQLite 用 `sqlite3` + `pandas.read_sql_query`。
- 记录形状、列名、dtype 到 result 的 `data_quality`。

### 2. 数据质量审计（只报告，不静默修）
- 用 `vizkit.audit_dataframe(df)` 得到：行/列数、缺失计数与比例、重复行、每列基数、
  数值列的 min/max/mean/median/std 与 IQR 异常值。
- 用 `vizkit.detect_column_kinds(df)` 判型（continuous / categorical / datetime / id）。
- 用 `vizkit.match_known_columns(df)` 把列名/单位与内置的 Concrete/Iris/Wine 参考
  字典核对（**只核对名称与单位，所有数值仍从实际文件重算**；不匹配时用文件自身的
  列名）。
- 把结果写入 `/app/output/data_quality.json` 与 result 的 `data_quality`。

### 3. 清洗（显式规则 + 记录）
- 每做一件事都写进 `cleaning_rules`：例「缺失 3 行删去」「-999 视为缺失」「重复 2 行
  去重后 n=148」「X 列按中位数填充（仅 1 处）」。
- 默认**不**删异常值，只标记并在 `uncertainty` 说明；除非数据字典明确说它是错误。
- 类型混杂（object 里混数值）要先归一到一致类型，记录规则。

### 4. 统计（先验假设，再选检验）
- 描述统计用 `vizkit.describe_numeric`（n/mean/median/std/SEM/95%CI/分位数）。
- 组间比较用 `vizkit.group_comparison`：自动做 Shapiro-Wilk（正态）与 Levene（方差
  齐性）；2 组满足假设用 t 检验（方差不齐用 Welch），不满足用 Mann-Whitney U；>2 组
  满足假设用单因素 ANOVA，否则 Kruskal-Wallis。**必须报告所用检验、统计量、p 值与
  假设检验结果**，并把假设不成立写进 `uncertainty`。
- 相关用 `vizkit.correlation_matrix`（Pearson/Spearman，报告 r 与 p）。
- 样本量 n 必须进入图或图注。

### 5. 选图（用 `vizkit.recommend_chart` 的决策规则）
依据「数据类型 × 分析目的」选型，并说明理由与不推荐的图型。常见映射：

| 数据类型 × 目的 | 推荐 | 禁止/避免 |
|-|-|-|
| 分类 → 连续，比较（≤6 组） | 箱线图+抖动散点（首选）或带误差线柱状图 | 饼图、3D 柱、截断基线 |
| 分类 → 连续，比较（7–15 组） | 按中位数排序的横向条形/箱线 | 拥挤的单图柱状 |
| 分类 → 连续，比较（>15 组） | 分面小倍数（每类一 panel） | 硬塞进一张图 |
| 连续，分布 | 直方图（报告 bin 数）或 KDE，偏态用经验 CDF | 饼图 |
| 分类 → 连续，分布 | 箱线+小提琴+抖动点（小 n）或 ridgeline（大 n） | 无误差线的重叠柱 |
| 连续 × 连续，相关 | 散点；必要时加回归线（报告 r/p/n） | 无序点连线（虚假顺序） |
| 时间 → 连续，趋势 | 折线（按时间序连接），可加 CI 带 | 并列柱、饼图 |
| 构成（部分-整体） | 百分比堆叠条形；段 >4 用横向堆叠 | >4 段的饼图、3D 饼 |
| 分类 × 分类 | 分组条形或计数/比例热图 | 饼图矩阵 |
| 多变量相关（≤6 变量） | 带数值标注的相关热图（PuOr 色标）或散点矩阵 | rainbow 热图 |

若 `recommend_chart` 的输入判定拿不准，先回看 `detect_column_kinds` 结果，必要时读
数据字典确认，再定。

### 6. 编码与标注
- 精度顺序：位置 > 长度 > 角度/面积。定量比较用位置/长度，不用角度、面积、3D 体积。
- 类别 ≤8 用 Okabe-Ito 色板（`vizkit.categorical_palette`），灰度可用
  `vizkit.grayscale_distinguishable` 检查；必要时叠加形状/明度。
- 连续映射用 viridis/cividis/magma；发散用 PuOr（灰度可辨）。色标必须画 colorbar 并
  标量纲。
- 坐标轴：写清标目 + 单位；对数轴在刻度/标签写明"log10(x)"；柱状图 y 轴从 0 起。
- 误差线：必须在图注或轴旁写清 SD / SE / 95% CI（`vizkit.bar_with_error` 会内嵌
  error_kind 标注）。
- 显著性：用 `vizkit.pvalue_stars`（ns / * / ** / *** 对应 0.05/0.01/0.001），并写明
  所用检验与 p 值、阈值。
- 多面板用 (a)(b)(c) 编号；图例放图内或图下，单一系列不画冗余图例。

### 7. 可读性
- 最小字号 ≥7 pt（正文图常用 8 pt）；网格线浅灰置于数据之下；上/右边框去掉
  （`vizkit.apply_theme()` 已设）。
- 类别过多时排序 + 分面，不硬塞；检查灰度打印可辨（Okabe-Ito 默认满足）。

### 8. 导出
- 用 `vizkit.save_figure(fig, path_base, formats=("pdf","png"), dpi=300, columns=…)`。
- 字体嵌入：`vizkit.apply_theme()` 已设 `pdf.fonttype=42`、`ps.fonttype=42`。
- 中文：先 `vizkit.set_cjk_font()`；找不到 CJK 字体就改用英文标签（如实说明）。
- 画布宽：单栏 `columns=1.0`（≈89 mm），1.5 栏 `columns=1.5`，双栏 `columns=2.0`。

### 9. 复核（交付前）
- 用 `vizkit.verify_figure_values(result)` 做轻量自洽检查（图注 n 与统计块一致等）。
- 逐元素核对：图上数值/刻度/单位/图例/误差线/显著性/色标都能在源数据里找到对应。
- 重跑脚本一次，确认结果一致、无随机差异（散点抖动用固定种子 `default_rng(0)`）。

### 10. 写输出
- `/app/output/result.json`（见下）、`data_quality.json`、`statistics.json`、
  `figure_*.pdf/png`、`run.log`、绘图脚本本身。
- `result.json` 的 `output_contract` 字段：把输入 case 的 `output_contract` 字段
  **原样拷入**，并逐项标注 fulfilled / partial / missing。

## 五、result.json 结构

以 `/skills/weekly-skill/templates/result_template.json` 为模板，字段：

- `case_id`：必填，取自 case.json。
- `status`：`completed | partial | failed`（部分完成必须说明边界）。
- `figures[]`：`label/path/title/caption/export/note`；caption 用
  `vizkit.build_caption` 生成。
- `statistics`：描述统计、组间比较（含假设检验结果）、相关矩阵、版本号。
- `data_quality`：审计结果（缺失/重复/异常/基数）。
- `cleaning_rules[]`：每条清洗动作的显式说明。
- `sources[]`：case.json / task.md / 数据文件 / 论文 PDF 等来源定位。
- `uncertainty[]`：假设不成立、样本量不足、无法解释的异常、降级处理等。
- `change_records[]`：运行间变更与原因。
- `output_contract`：输入契约字段原样 + 完成状态标注。

## 六、异常与降级处理

| 情况 | 处置 |
|-|-|
| 缺失值 | 报告计数与比例；规则化处理（删/填/标记）并记录，不静默删 |
| 异常值 | 用 IQR 标记，默认保留并在图注/uncertainty 说明；仅在字典确认为错误时修正 |
| 重复记录 | 报告数量，去重后报告前后 n |
| 样本量过小（组 n<5） | 不跑参数检验，只做描述统计并在 uncertainty 说明 |
| 类别过多（>15） | 分面/排序/合并低频类，并在图注说明合并规则 |
| 非正态/方差不齐 | 换非参数检验，报告假设检验 p 值 |
| pandas/scipy/matplotlib 缺失 | 如实写进 uncertainty，降级为纯 numpy + 文本结果，不编造 |
| 导出失败/字体缺失/权限不足 | 捕获异常，写出部分产物，status=partial/failed，记录 traceback |
| 查询失败（SQL） | 记录 SQL、错误与尝试，不静默跳过 |
| 无法解释的结果 | 明确标注，不编造解释 |

## 七、最小调用与代码配方

完整流程见 `examples/example_usage.md`。首选入口：

```bash
python3 /app/work/pipeline.py --case /input/case.json --task /input/task.md \
    --out /app/output
```

常用配方（均从 `vizkit` 导入，先 `sys.path.insert(0, "<脚本目录>")`）：

- 比较两组/多组：`vizkit.group_comparison(groups, labels)` +
  `vizkit.box_violin(groups, labels, value_name=…, group_name=…)`。
- 带误差线柱状：`vizkit.bar_with_error(labels, means, errors, error_kind="sd", …)`。
- 相关：`vizkit.scatter_regression(x, y, xlabel=…, ylabel=…, fit=True)`。
- 时间序列：`vizkit.line_series(x, y, xlabel=…, ylabel=…)`。
- 分布：`vizkit.histogram(values, xlabel=…)`。
- 相关矩阵：`vizkit.corr_heatmap(df, method="pearson")`。
- 导出：`vizkit.save_figure(fig, path_base, formats=("pdf","png"), dpi=300, columns=1.0)`。
- 图注：`vizkit.build_caption(label, what, n, units, error_kind, test, p, source=…)`。
- 组结果：`vizkit.assemble_result(case_id, figures=…, statistics=…, …)` 后
  `vizkit.write_result_json(payload, "/app/output/result.json")`。

## 八、交付前自查清单

1. 图上每个视觉元素都能在源数据中找到对应数值。
2. 坐标轴有标目与单位；柱/条形图基线未截断；对数轴已标注。
3. 误差线写清 SD/SE/CI；显著性标记写清检验与 p 值；n 出现在图或图注。
4. 配色色盲友好且灰度可辨；色标有 colorbar 与量纲；多面板有 (a)(b)(c) 编号。
5. 图注独立可读：画了什么、n、单位、误差线口径、检验与 p、来源。
6. 已导出矢量（PDF/SVG，字体嵌入）+ ≥300 dpi PNG，尺寸匹配目标栏宽，最小字号 ≥7 pt。
7. `result.json` 含 `case_id` 与全部 `output_contract` 字段，status/sources/
   uncertainty/change_records 齐备且诚实。
8. 脚本可重跑；散点抖动用固定种子；随机结果可复现。
