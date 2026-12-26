# 最小调用示例（示意，非正式案例结果）

> 以下输入与输出均为**示意数据**，用于说明接口与完整使用流程；它不是本题 3 个固定案例（Concrete / Iris / Wine）的正式结果，也不得冒充正式案例结果。

## 环境

- 运行时已预装 `scientific-python`（numpy、pandas、matplotlib、scipy）与 SQLite。
- 本 Skill 的脚本（`vizkit.py`、`pipeline.py`）位于 `/skills/weekly-skill/scripts/`
  （或 `/app/submission/scripts/`）。

## 步骤 1：定位并复制脚本

```bash
SD=$(find /skills /app -name vizkit.py -not -path '*/__pycache__/*' 2>/dev/null | head -1 | xargs dirname)
mkdir -p /app/work && cp "$SD"/*.py /app/work/
```

## 步骤 2：读案例（case.json / task.md 决定一切）

```bash
cat /input/case.json      # case_id、output_contract、数据文件路径、数据字典
cat /input/task.md        # 案例任务：数据要回答什么、要画什么图
ls /input/                # 数据文件（CSV / SQLite）与必要的材料
```

## 步骤 3：一键运行端到端入口（首选）

```bash
python3 /app/work/pipeline.py \
    --case /input/case.json \
    --task /input/task.md \
    --out /app/output
```

不传 `--data` 时自动扫描 `/input` 找数据文件（CSV/TSV/SQLite 均可）。

产物（示意）：

- `/app/output/data_quality.json` — 缺失、重复、异常值、基数审计
- `/app/output/statistics.json` — 描述统计 + 假设检验（Shapiro-Wilk/Levene →
  t/Welch/Mann-Whitney/ANOVA/Kruskal-Wallis，两两比较 Holm 校正）
- `/app/output/figure_*.pdf` / `.png` — 按 task.md 关键词生成的任务图（矢量 + ≥300 dpi）
- `/app/output/data_cleaned.csv`、`/app/output/run.log`、`/app/output/scripts/` — 复现证据
- `/app/output/result.json` — 结构化结果（case_id、status、sources、uncertainty、
  change_records、output_contract 回填与完成状态）

## 步骤 4：复核并按任务补强（手动配方示意）

自动入口没有覆盖任务特殊要求时（例如指定某两列的组合、特定的分组柱状图），补图并
并入 `result.json["figures"]`。示意脚本片段（数据为伪造，仅演示接口）：

```python
import sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import vizkit
import numpy as np

vizkit.apply_theme()
g_a = np.random.default_rng(0).normal(5.0, 1.0, 30).tolist()
g_b = np.random.default_rng(1).normal(5.9, 1.1, 30).tolist()
comp = vizkit.group_comparison([g_a, g_b], ["control", "treatment"])
fig, ax = vizkit.box_violin([g_a, g_b], ["control", "treatment"],
                            value_name="measured value", group_name="group")
saved = vizkit.save_figure(fig, "/app/output/fig_demo", formats=("pdf", "png"), dpi=300)
caption = vizkit.build_caption(
    "Figure 1", "Measured value by group",
    sum(g["n"] for g in comp["groups"]), units="a.u.",
    error_kind="sd", test=comp.get("test"), p=comp.get("p_value"),
    source="/input/demo.csv")
print(caption)
```

## 步骤 5：自查

- 图上每个视觉元素都能在源数据里找到对应数值；
- 坐标轴有标目与单位，误差线写清 SD/SE/CI；
- 显著性标记写清所用检验与 p 值，样本量 n 出现在图或图注中；
- 配色色盲友好且灰度可辨，基线不被截断；
- 已导出矢量（PDF/SVG）与 ≥300 dpi 位图，字体已嵌入；
- `result.json` 含 `case_id` 与全部 `output_contract` 字段，状态诚实。
