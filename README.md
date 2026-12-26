# Scientific Data Visualization Skill

A reusable **Skill for Agentic Science Playground** (challenge `challenge-9562cc8d`,
「科研数据可视化」) that turns a raw scientific data table into a publication-ready
figure with reproducible evidence.

## What it does

`SKILL.md` encodes an ordered, reproducible pipeline:

1. read the data dictionary & field semantics
2. data-quality audit (missing / duplicates / outliers / cardinality) — report, never silently mutate
3. explicit, documented cleaning rules
4. assumption-checked statistics (Shapiro-Wilk, Levene → t / Welch / Mann-Whitney / ANOVA / Kruskal-Wallis)
5. chart-type selection by *data type × analysis goal* (with explicit anti-patterns: no pie for comparison, no truncated baselines, no rainbow)
6. colorblind-safe + grayscale-checked encoding (Okabe-Ito palette)
7. statistical annotation (error bars labeled SD/SE/CI, significance stars + test + p, sample size n)
8. journal-standard export (vector PDF/SVG with embedded fonts + ≥300 dpi PNG, column-width aware)
9. a reproducible `result.json` (`case_id`, status, sources, uncertainty, change records, output contract)

## Files

- `SKILL.md` — the Skill instructions (YAML frontmatter + autopilot-first workflow + hard rules + recipes)
- `scripts/vizkit.py` — reusable toolkit (palette, theme, audit, chart selection, statistics, plotting, export, captions, verification)
- `scripts/pipeline.py` — one-command autopilot (CSV/TSV/SQLite → figures + result.json, contract echo, run log)
- `scripts/requirements.txt` — dependencies (numpy, pandas, matplotlib, scipy)
- `templates/result_template.json` — result.json template
- `examples/example_usage.md` — minimal call example (illustrative, not official case results)
- `SUBMISSION.md` — task / design / expected effect

## Usage

```bash
python3 scripts/pipeline.py \
    --case /input/case.json \
    --task /input/task.md \
    --out /app/output
```

See `examples/example_usage.md` and `SKILL.md` for the full workflow and code recipes.
