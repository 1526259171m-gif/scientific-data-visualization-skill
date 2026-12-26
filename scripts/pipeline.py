#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pipeline.py — end-to-end reproducible pipeline skeleton for a single case.

Usage (inside the harness runtime, after the data file is located):

    python3 pipeline.py \
        --case /input/case.json \
        --task /input/task.md \
        --data /input/data.csv            # or /input/data.sqlite --table NAME
        --out /app/output

It performs the honest, ordered chain and writes into `--out`:

    data_quality.json    audit (missing / duplicates / outliers / cardinality)
    statistics.json      descriptive stats + any group comparison it can infer
    figure_*.pdf/.png    one or more publication-ready figures (auto-EDA default)
    result.json          the reproducible envelope with case_id + status
    run.log              the commands / versions used

The auto-EDA figure is a *starting point*, never a substitute for reading the
case task. The agent must read task.md, identify the exact figure requested,
and adapt the plot accordingly (vizkit.recommend_chart gives the decision).
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import traceback
from pathlib import Path

# Allow running the bundled scripts dir directly.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import vizkit  # noqa: E402

try:
    import pandas as pd
    HAS_PANDAS = True
except Exception:
    pd = None
    HAS_PANDAS = False

try:
    import numpy as np
except Exception:
    np = None


def log(path: Path, message: str) -> None:
    line = f"[pipeline] {message}\n"
    with open(path, "a", encoding="utf-8") as f:
        f.write(line)


def load_data(data_path: str, table: str = None):
    """Load a CSV or SQLite table into a DataFrame (or dict of tables)."""
    if not HAS_PANDAS:
        raise RuntimeError("pandas is required but unavailable")
    p = Path(data_path)
    if not p.exists():
        raise FileNotFoundError(f"data file not found: {data_path}")
    if p.suffix.lower() in (".csv", ".tsv", ".txt", ".data"):
        sep = "\t" if p.suffix.lower() == ".tsv" else ","
        # First pass with the stated separator; fall back to common ones.
        for s in (sep, ",", ";", r"\s+", "\t"):
            try:
                df = pd.read_csv(p, sep=s)
                if df.shape[1] > 1:
                    return df
            except Exception:
                continue
        return pd.read_csv(p)
    if p.suffix.lower() in (".db", ".sqlite", ".sqlite3"):
        con = sqlite3.connect(str(p))
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        if not tables:
            raise ValueError(f"SQLite database {data_path} has no tables")
        if table and table in tables:
            return pd.read_sql_query(f'SELECT * FROM "{table}"', con)
        if len(tables) == 1:
            return pd.read_sql_query(f'SELECT * FROM "{tables[0]}"', con)
        return {t: pd.read_sql_query(f'SELECT * FROM "{t}"', con) for t in tables}
    raise ValueError(f"unsupported data file: {data_path} (expected CSV/TSV/SQLite)")


def read_case(case_path: str) -> dict:
    p = Path(case_path)
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="reproducible scientific-vis pipeline")
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--task", default="/input/task.md")
    ap.add_argument("--data", required=True)
    ap.add_argument("--table", default=None, help="SQLite table name (if multiple)")
    ap.add_argument("--out", default="/app/output")
    args = ap.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    runlog = out / "run.log"
    versions = {
        "python": sys.version.split()[0],
        "pandas": pd.__version__ if HAS_PANDAS else None,
        "numpy": np.__version__ if np else None,
    }
    log(runlog, f"versions {json.dumps(versions)}")
    log(runlog, f"case={args.case} data={args.data} out={args.out}")

    result = {
        "case_id": None,
        "status": "failed",
        "figures": [],
        "statistics": {},
        "data_quality": {},
        "cleaning_rules": [],
        "sources": [args.data, args.case, args.task],
        "uncertainty": [],
        "change_records": [],
        "output_contract": {},
    }

    try:
        case = read_case(args.case)
        result["case_id"] = case.get("case_id") or case.get("caseId") or \
            Path(args.data).stem
        result["output_contract"] = case.get("output_contract") or case.get(
            "outputs") or {}
        if args.task and Path(args.task).exists():
            result["sources"].append(args.task)

        data = load_data(args.data, args.table)
        if isinstance(data, dict):
            # Multiple tables: pick the largest as primary, keep the rest named.
            primary_name = max(data, key=lambda k: data[k].shape[0])
            df = data[primary_name]
            result["change_records"].append(
                f"SQLite has {len(data)} tables {list(data.keys())}; "
                f"primary={primary_name}")
        else:
            df = data

        # 1. audit
        dq = vizkit.audit_dataframe(df)
        result["data_quality"] = dq
        vizkit.write_result_json(dq, str(out / "data_quality.json"))
        kinds = vizkit.detect_column_kinds(df)
        result["statistics"]["column_kinds"] = kinds

        # 2. cleaning rules are *documented*, not silently applied
        rules = []
        dup = dq.get("duplicate_rows", 0)
        if dup:
            rules.append(f"duplicate_rows={dup} (drop or keep decided per task)")
        miss_cols = [c for c, v in dq["columns"].items()
                     if v.get("missing", 0) > 0]
        if miss_cols:
            rules.append(f"columns with missing values: {miss_cols}")
        out_cols = [c for c, v in dq["columns"].items()
                    if v.get("outlier_iqr", 0) > 0]
        if out_cols:
            rules.append(f"columns with IQR outliers: {out_cols} "
                         "(flag, do not silently drop)")
        result["cleaning_rules"] = rules

        # 3. descriptive statistics for numeric columns
        num_cols = [c for c, k in kinds["kinds"].items() if k == "continuous"]
        desc = {c: vizkit.describe_numeric(df[c].dropna().tolist())
                for c in num_cols}
        result["statistics"]["numeric_summary"] = desc

        # 4. a safe default figure: distributions of up to 4 numeric columns
        for i, c in enumerate(num_cols[:4]):
            fig, ax, info = vizkit.histogram(df[c].dropna().tolist(),
                                             xlabel=str(c), columns=1.0)
            base = str(out / f"figure_{i + 1}")
            saved = vizkit.save_figure(fig, base, formats=("pdf", "png"), dpi=300)
            plt_close(fig)
            result["figures"].append({
                "label": f"figure_{i + 1}",
                "path": base,
                "title": f"Distribution of {c}",
                "caption": vizkit.build_caption(
                    f"Figure {i + 1}", f"Distribution of {c}",
                    info["n"], units="(as recorded in source)",
                    error_kind=None, source=args.data),
                "export": saved,
                "note": "auto-EDA default; replace with the figure the task asks for",
            })

        # 5. group comparison if exactly one categorical x one continuous
        cat_cols = [c for c, k in kinds["kinds"].items()
                    if k in ("categorical", "categorical-or-ordinal")]
        if cat_cols and num_cols:
            cat = cat_cols[0]
            val = num_cols[0]
            groups = []
            labels = []
            for label, sub in df.groupby(cat, dropna=True):
                labels.append(str(label))
                groups.append(sub[val].dropna().tolist())
            if 2 <= len(groups) <= 12:
                comp = vizkit.group_comparison(groups, labels)
                result["statistics"]["group_comparison"] = {
                    "group_col": cat, "value_col": val, **comp}
                fig, ax = vizkit.box_violin(groups, labels,
                                            value_name=str(val),
                                            group_name=str(cat))
                base = str(out / "figure_group_comparison")
                saved = vizkit.save_figure(fig, base, formats=("pdf", "png"), dpi=300)
                plt_close(fig)
                err = "sd"
                result["figures"].append({
                    "label": "figure_group_comparison",
                    "path": base,
                    "title": f"{val} by {cat}",
                    "caption": vizkit.build_caption(
                        "Figure", f"{val} by {cat}", sum(g["n"] for g in comp["groups"]),
                        units="(as recorded in source)", error_kind=err,
                        test=comp.get("test"), p=comp.get("p_value"),
                        source=args.data),
                    "export": saved,
                    "note": "auto-inferred comparison; verify against task.md",
                })

        # 6. assemble
        result["statistics"]["versions"] = versions
        result["status"] = "completed"
        vizkit.write_result_json(result, str(out / "result.json"))
        log(runlog, f"done; figures={len(result['figures'])} status={result['status']}")
        return 0
    except Exception as exc:  # noqa: BLE001 - honest partial result on failure
        result["status"] = "failed"
        result["uncertainty"].append(f"pipeline error: {exc!r}")
        result["change_records"].append(traceback.format_exc(limit=5))
        try:
            vizkit.write_result_json(result, str(out / "result.json"))
        except Exception:
            pass
        log(runlog, f"FAILED: {exc!r}")
        print(f"pipeline failed: {exc!r}", file=sys.stderr)
        return 2


def plt_close(fig):
    try:
        import matplotlib.pyplot as _plt
        _plt.close(fig)
    except Exception:
        pass


if __name__ == "__main__":
    raise SystemExit(main())
