# 最小调用示例（示意，非正式案例结果）

> 以下输入与输出均为**示意数据**，用于说明接口与完整使用流程；它不是本题 3 个固定案例（Concrete / Iris / Wine）的正式结果，也不得冒充正式案例结果。

## 环境

- 运行时已预装 `scientific-python`（numpy、pandas、matplotlib、scipy）与 SQLite。
- Skill 被安装到 `/skills/weekly-skill`，其脚本位于 `/skills/weekly-skill/scripts/`。

## 步骤 1：读案例与数据字典

```bash
cat /input/case.json      # 含 case_id、output_contract、数据文件路径
cat /input/task.md        # 案例任务：数据要回答什么、要画什么图
ls /input/                # 数据文件（CSV / SQLite）与必要的材料
```

## 步骤 2：把可复用脚本复制到工作目录（或直接引用）

```bash
mkdir -p /app/work && cp /skills/weekly-skill/scripts/*.py /app/work/
```

## 步骤 3：运行端到端骨架（自动 EDA 起手）

```bash
python3 /app/work/pipeline.py \
    --case /input/case.json \
    --task /input/task.md \
    --data /input/iris.csv \
    --out /app/output
```

产物（示意）：

- `/app/output/data_quality.json` — 缺失、重复、异常值、基数审计
- `/app/output/statistics.json` — 描述统计与组间比较
- `/app/output/figure_*.pdf` / `.png` — 矢量 + 300 dpi 位图
- `/app/output/result.json` — 结构化结果（case_id、状态、来源、不确定性、变更记录）

## 步骤 4：按任务写具体图（示意脚本片段）

```python
import sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import vizkit

# 示意：比较两组的连续值（此处为伪造数据，仅演示接口）
vizkit.apply_theme()
import numpy as np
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
- 已导出矢量（PDF/SVG）与 ≥300 dpi 位图，字体已嵌入。
