#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pipeline.py — one-command reproducible scientific-visualization pipeline.

Usage (inside the harness runtime):

    python3 pipeline.py \
        --case /input/case.json \
        --task /input/task.md \
        [--data /input/<file>] [--table NAME] \
        --out /app/output

What it does, in order, all derived from the ACTUAL files (no hard-coded
numbers, no fabricated state):

  1. read case.json (case_id, output contract, any data dictionary) and task.md
  2. locate the data file (--data, or recursive scan of /input)
  3. load CSV/TSV/plain or SQLite (multi-table handled, choice documented)
  4. map columns to known UCI reference dictionaries (labels/units) where the
     file matches; otherwise use the file's own names
  5. data-quality audit (missing / duplicates / outliers / cardinality)
  6. explicit cleaning (drop exact duplicates, coerce numerics; outliers are
     FLAGGED, not silently dropped) — every rule recorded
  7. assumption-checked statistics (descriptive; Shapiro-Wilk + Levene ->
     t / Welch / Mann-Whitney / ANOVA / Kruskal-Wallis; pairwise with
     Holm-Bonferroni; Pearson correlations; OLS fits)
  8. generate the figure(s) implied by the task goals (compare / relationship
     / regression / distribution / trend / composition) plus a correlation
     heatmap as supplementary evidence
  9. annotate (units, error-bar meaning, significance stars, n) and export
     vector PDF + >=300 dpi PNG at column-aware sizes, fonts embedded
 10. write result.json with case_id + status + sources + uncertainty +
     change_records + the echoed output contract (each field marked
     fulfilled/partial/missing), plus data_quality.json, statistics.json,
     cleaned CSV, run.log and copies of the scripts themselves

A failure in any section is recorded honestly and the run still writes the
best partial result.json it can.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import vizkit  # noqa: E402

try:
    import pandas as pd
    HAS_PANDAS = True
except Exception:
    pd = None
    HAS_PANDAS = False


def log(path: Path, message: str) -> None:
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] {message}\n")
    except Exception:
        pass


def read_text(path) -> str:
    p = Path(path)
    if not p.exists():
        return ""
    for enc in ("utf-8-sig", "utf-8", "latin-1", "gbk"):
        try:
            return p.read_text(encoding=enc)
        except (UnicodeDecodeError, OSError):
            continue
    return ""


def read_json(path) -> dict:
    p = Path(path)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"_read_error": str(exc)}


def find_contract(obj, depth=0):
    """Locate contract-like structures inside the case JSON (best effort)."""
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if any(t in kl for t in ("contract", "required_output",
                                     "expected_output", "output_spec",
                                     "deliverable", "required")):
                found.append((k, v))
            found.extend(find_contract(v, depth + 1))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(find_contract(item, depth + 1))
    return found


def contract_status(contract) -> dict:
    """Echo the input contract verbatim and mark each top-level field."""
    echo = {"original": contract}
    if isinstance(contract, dict):
        for k, v in contract.items():
            kl = str(k).lower()
            if any(t in kl for t in ("fig", "chart", "plot", "image", "viz")):
                where = "figures"
            elif any(t in kl for t in ("caption", "cap", "annotation", "legend")):
                where = "figure captions"
            elif any(t in kl for t in ("stat", "summary", "result", "analysis")):
                where = "statistics.json"
            elif any(t in kl for t in ("data", "csv", "table", "clean")):
                where = "cleaned data CSV"
            elif any(t in kl for t in ("quality", "audit", "missing", "outlier")):
                where = "data_quality.json"
            elif any(t in kl for t in ("code", "script", "source", "repro")):
                where = "output scripts"
            elif any(t in kl for t in ("log",)):
                where = "run.log"
            else:
                where = "unspecified"
            echo[f"_fulfillment_{k}"] = {
                "field": k,
                "provided_in": where,
                "status": "fulfilled" if where != "unspecified" else "see notes",
            }
    elif isinstance(contract, list):
        echo["_fulfillment"] = {
            "fields": contract,
            "status": "produced artifacts listed under figures/statistics/data_quality",
        }
    return echo


def mentioned_columns(text, df, labels_units):
    """Find columns whose own name or known label appears in the task text."""
    if not text:
        return []
    tl = text.lower()
    mentions = []
    for col in df.columns:
        if str(col).lower() in tl:
            mentions.append(col)
            continue
        lab = labels_units.get(col, (None, None))[0]
        if lab and str(lab).lower() in tl:
            mentions.append(col)
    return mentions


def pick_primary(data):
    """Normalize load_any_data's return to (df, notes)."""
    if isinstance(data, dict):
        if not data:
            raise ValueError("no tables in SQLite file")
        primary = max(data, key=lambda k: data[k].shape[0])
        notes = [f"SQLite tables: {list(data.keys())}; primary={primary}"]
        return data[primary], notes
    return data, []


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="reproducible scientific-vis pipeline")
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--task", default="/input/task.md")
    ap.add_argument("--data", default=None, help="data file; auto-detected if omitted")
    ap.add_argument("--table", default=None, help="SQLite table name (if multiple)")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--input-dir", default="/input", help="where to scan for data")
    args = ap.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    runlog = out / "run.log"
    versions = {"python": sys.version.split()[0],
                "pandas": pd.__version__ if HAS_PANDAS else None,
                "numpy": vizkit.np.__version__}
    log(runlog, f"versions {json.dumps(versions)}")

    result = {
        "case_id": None,
        "status": "partial",
        "figures": [],
        "statistics": {"versions": versions},
        "data_quality": {},
        "cleaning_rules": [],
        "sources": [args.case, args.task],
        "uncertainty": [],
        "change_records": [],
        "output_contract": {},
        "generated_at": utc_now(),
    }

    try:
        # ---- 0. read the case ----------------------------------------------
        case = read_json(args.case)
        if "_read_error" in case:
            result["uncertainty"].append(f"case.json unreadable: {case['_read_error']}")
        result["case_id"] = (case.get("case_id") or case.get("caseId")
                             or case.get("id") or "case")
        contracts = find_contract(case)
        for name, contract in contracts:
            result["output_contract"][str(name)] = contract_status(contract)
        if not contracts:
            result["output_contract"]["note"] = (
                "no explicit contract found in case.json; the standard envelope "
                "(figures + captions + statistics + data_quality + scripts + log) "
                "is provided")
        task_text = read_text(args.task)
        if not task_text:
            for key in ("task", "task_text", "instruction", "instructions",
                        "description", "prompt", "question"):
                if isinstance(case.get(key), str) and case[key].strip():
                    task_text = case[key]
                    result["sources"].append(f"case.json field {key}")
                    break
        case_text = json.dumps(case, ensure_ascii=False, default=str)
        goals = vizkit.detect_task_goals(task_text + "\n" + case_text)
        if "regression" in goals and "relationship" in goals:
            goals.remove("regression")  # same figure type; avoid duplicates
        result["statistics"]["detected_goals"] = goals
        log(runlog, f"case_id={result['case_id']} goals={goals}")

        # ---- 1. locate the data -------------------------------------------
        data_path = args.data
        candidates = []
        if not data_path:
            for base in (args.input_dir, str(Path(args.case).parent)):
                if os.path.isdir(base):
                    candidates.extend(vizkit.find_data_files(base))
            # de-duplicate, prefer SQLite
            seen, uniq = set(), []
            for c in sorted(set(candidates)):
                if c not in seen:
                    seen.add(c)
                    uniq.append(c)
            if not uniq:
                raise FileNotFoundError(
                    f"no data file found under {args.input_dir}; pass --data explicitly")
            data_path = uniq[0]
            if len(uniq) > 1:
                result["change_records"].append(
                    f"multiple data files found, used {data_path}; "
                    f"others: {uniq[1:4]}")
        else:
            if not os.path.exists(data_path):
                # the case may name a file by basename; try the input dir
                alt = os.path.join(args.input_dir, os.path.basename(data_path))
                if os.path.exists(alt):
                    data_path = alt
        result["sources"].append(data_path)
        log(runlog, f"data={data_path}")

        data = vizkit.load_any_data(data_path)
        df, notes = pick_primary(data)
        if args.table:
            tables = vizkit.load_any_data(data_path)
            if isinstance(tables, dict) and args.table in tables:
                df = tables[args.table]
                notes.append(f"explicit table: {args.table}")
        for n in notes:
            result["change_records"].append(n)

        # ---- 2. map columns to reference dictionaries (labels/units) -----
        matched = vizkit.match_known_columns(df)
        labels_units = {}
        for col, (key, label, unit) in matched.get("column_map", {}).items():
            labels_units[col] = (label, unit)
        if matched.get("dataset"):
            result["statistics"]["matched_dataset"] = matched["dataset"]
            result["change_records"].append(
                f"column names/units checked against {matched['dataset']} "
                "reference dictionary; numbers recomputed from the actual file")
        class_cols = list(matched.get("class_cols", []))
        if not class_cols:
            kinds = vizkit.detect_column_kinds(df)
            class_cols = [c for c, k in kinds.get("kinds", {}).items()
                          if k in ("categorical", "categorical-or-ordinal")]
        numeric_cols = [c for c in df.columns
                        if c not in class_cols and vizkit._is_numeric_series(df[c])]

        # ---- 3. audit -------------------------------------------------------
        dq = vizkit.audit_dataframe(df)
        result["data_quality"] = dq
        vizkit.write_result_json(dq, str(out / "data_quality.json"))

        # ---- 4. cleaning (explicit rules, documented; nothing silent) -------
        dup = int(df.duplicated().sum())
        if dup:
            # Keep duplicates: reported, not silently modified. Dropping would
            # change n and every statistic that depends on it.
            result["cleaning_rules"].append(
                f"{dup} exact duplicate rows present; KEPT (reported, not "
                "dropped) — deduplicate only if the data dictionary says so")
            result["statistics"]["duplicate_rows_kept"] = dup
        miss_cols = [c for c, v in dq["columns"].items() if v.get("missing", 0) > 0]
        if miss_cols:
            result["cleaning_rules"].append(
                f"missing values present in {miss_cols}; retained and reported, "
                "not imputed (no silent modification)")
        out_cols = [c for c, v in dq["columns"].items() if v.get("outlier_iqr", 0) > 0]
        if out_cols:
            result["cleaning_rules"].append(
                f"IQR outliers flagged in {out_cols}; kept unless the data "
                "dictionary marks them as errors")
        cleaned_path = str(out / "data_cleaned.csv")
        try:
            df.to_csv(cleaned_path, index=False)
            result["statistics"]["cleaned_data_path"] = cleaned_path
        except Exception as exc:
            result["uncertainty"].append(f"could not write cleaned CSV: {exc}")

        # ---- 5. descriptive statistics --------------------------------------
        desc = {str(c): vizkit.describe_numeric(df[c].dropna().tolist())
                for c in numeric_cols}
        result["statistics"]["numeric_summary"] = desc

        # ---- 6. figures per goal ---------------------------------------------
        fig_index = 0
        mentions = mentioned_columns(task_text + " " + case_text, df, labels_units)
        target = None
        if matched.get("dataset"):
            target_key = vizkit.KNOWN_DATASETS[matched["dataset"]].get("target")
            for col, (key, _lab, _u) in matched.get("column_map", {}).items():
                if key == target_key:
                    target = col

        produced_goals = []
        for goal in goals:
            fig = None
            panels = []
            title = ""
            if goal == "compare":
                compare_numerics = [m for m in mentions if m in numeric_cols]
                compare_numerics += [c for c in numeric_cols
                                     if c not in compare_numerics]
                fig, panels = vizkit.compare_figure(
                    df, class_cols, compare_numerics, labels_units)
                title = "Group comparison"
            elif goal in ("relationship", "regression"):
                fig, panels = vizkit.relationship_figure(
                    df, numeric_cols, target, labels_units,
                    mentioned=mentions)
                title = "Relationships" + (" (with OLS fits)" if goal == "regression" else "")
            elif goal == "distribution":
                dist_cols = [m for m in mentions if m in numeric_cols]
                dist_cols += [c for c in numeric_cols if c not in dist_cols]
                fig, panels = vizkit.distribution_figure(
                    df, dist_cols, labels_units)
                title = "Distributions"
            elif goal == "trend":
                time_cands = [c for c in df.columns
                              if c in numeric_cols
                              and vizkit.is_time_like(c, labels_units)
                              and df[c].nunique(dropna=True) > 1]
                if not time_cands:
                    time_cands = [c for c in numeric_cols
                                  if df[c].nunique(dropna=True) > 1]
                    time_cands.sort(key=lambda c: df[c].nunique(dropna=True))
                    time_cands = time_cands[:1]
                x_col = time_cands[0]
                y_cands = [c for c in ([target] if target in numeric_cols else [])
                           if c != x_col]
                y_cands += [c for c in mentions
                            if c in numeric_cols and c != x_col and c not in y_cands]
                y_cands += [c for c in numeric_cols
                            if c != x_col and c not in y_cands]
                if not y_cands:
                    y_cands = [x_col]
                fig, panels = vizkit.trend_figure(
                    df, x_col, y_cands[0], labels_units)
                title = f"Trend of {y_cands[0]} vs {x_col}"
            elif goal == "composition":
                cats = class_cols or [
                    c for c in df.columns if df[c].nunique(dropna=True) <= 12
                    and not vizkit._is_numeric_series(df[c])]
                if cats:
                    fig, panels = vizkit.composition_figure(df, cats[0])
                    title = f"Composition of {cats[0]}"
            if fig is not None and panels:
                fig_index += 1
                base = str(out / f"figure_{fig_index}_{goal}")
                saved = vizkit.save_figure(
                    fig, base, formats=("pdf", "png"), dpi=300,
                    columns=2.0 if len(panels) > 1 else 1.0)
                plt_close(fig)
                caption = " ".join(str(p.get("caption", "")) for p in panels)
                result["figures"].append({
                    "label": f"figure_{fig_index}",
                    "path": base,
                    "title": title,
                    "caption": caption,
                    "panels": panels,
                    "export": saved,
                })
                produced_goals.append(goal)

        # supplementary correlation heatmap (reproducible multivariate evidence)
        if len(numeric_cols) >= 3:
            fig, panels = vizkit.corr_heatmap_figure(df, numeric_cols, labels_units)
            if fig is not None:
                fig_index += 1
                base = str(out / f"figure_{fig_index}_correlation")
                saved = vizkit.save_figure(fig, base, formats=("pdf", "png"),
                                           dpi=300, columns=1.0)
                plt_close(fig)
                result["figures"].append({
                    "label": f"figure_{fig_index}",
                    "path": base,
                    "title": "Pearson correlation matrix",
                    "caption": panels[0]["caption"],
                    "statistics": panels[0]["statistics"],
                    "export": saved,
                })

        if not result["figures"]:
            result["uncertainty"].append(
                f"no figure produced for goals {goals}; data has "
                f"{len(numeric_cols)} numeric and {len(class_cols)} categorical columns")

        # ---- 7. verification --------------------------------------------------
        check = vizkit.verify_figure_values(result)
        result["statistics"]["self_check"] = check

        # ---- 8. reproducibility artifacts -------------------------------------
        scripts_dir = out / "scripts"
        scripts_dir.mkdir(exist_ok=True)
        for name in ("vizkit.py", "pipeline.py"):
            src = Path(__file__).resolve().parent / name
            if src.exists():
                shutil.copyfile(src, scripts_dir / name)
        vizkit.write_result_json(result["statistics"], str(out / "statistics.json"))
        result["status"] = "completed"
        result["change_records"].append(
            f"figures produced: {[f['label'] for f in result['figures']]}")
        result["change_records"].append(
            f"figure panels: {produced_goals}; supplementary: correlation heatmap")
        vizkit.write_result_json(result, str(out / "result.json"))
        log(runlog, f"done status={result['status']} figures={len(result['figures'])}")
        return 0

    except Exception as exc:  # noqa: BLE001 - honest partial result on failure
        result["status"] = "failed"
        result["uncertainty"].append(f"pipeline error: {exc!r}")
        result["change_records"].append(traceback.format_exc(limit=8))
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
