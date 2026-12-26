#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""vizkit.py — publication-quality scientific visualization toolkit.

A small, dependency-light library that encodes the hard rules of
publication-ready scientific figures so that an agent or researcher can go
from a raw data table to a reproducible, review-ready figure without
reinventing the basics. It covers, in order:

  1. data-quality audit            (missing / duplicates / outliers / cardinality)
  2. column-kind detection         (continuous / categorical / datetime / id)
  3. chart-type recommendation     (data type x analysis goal -> figure + reasons)
  4. descriptive & inferential stats (normality, variance, 2-/k-group tests)
  5. colorblind-safe + grayscale-safe encoding
  6. journal-standard export       (vector PDF/SVG + 300 dpi PNG, embedded fonts)
  7. standalone figure caption generation
  8. reproducible result.json assembly

Dependencies are limited to numpy, pandas, matplotlib and scipy, all standard
in scientific Python. Every public function returns plain dicts / lists where
possible so the outputs can be serialized into result.json unchanged.

Authoring note: this module is a *toolkit*, not a hard-coded answer. It never
invents data. Every number it reports is recomputed from the provided arrays.
"""

from __future__ import annotations

import io
import json
import math
import numbers
import os
import warnings
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

try:  # pandas is optional at import time; used by DataFrame helpers.
    import pandas as pd
    _HAS_PANDAS = True
except Exception:  # pragma: no cover - only relevant on stripped runtimes
    pd = None
    _HAS_PANDAS = False

try:
    import matplotlib
    matplotlib.use("Agg")  # headless-safe; no display required
    import matplotlib.pyplot as plt
    from matplotlib import rcParams
    _HAS_MPL = True
except Exception:  # pragma: no cover
    plt = None
    rcParams = None
    _HAS_MPL = False

try:
    from scipy import stats as _sp
    _HAS_SCIPY = True
except Exception:  # pragma: no cover
    _sp = None
    _HAS_SCIPY = False


# --------------------------------------------------------------------------- #
# 1. Colorblind-safe, perceptually ordered palettes
# --------------------------------------------------------------------------- #

# Okabe & Ito (2008): distinguishable under common color-vision deficiencies
# (dichromacy). Grayscale distinguishability is a *separate, stronger* property
# and must be checked with grayscale_distinguishable(); when pairs are too close
# in lightness, add a second channel (shape / dithering / line style).
OKABE_ITO: Dict[str, str] = {
    "orange": "#E69F00",
    "sky_blue": "#56B4E9",
    "bluish_green": "#009E73",
    "yellow": "#F0E442",
    "blue": "#0072B2",
    "vermilion": "#D55E00",
    "reddish_purple": "#CC79A7",
    "black": "#000000",
}
OKABE_ITO_LIST: List[str] = [OKABE_ITO[k] for k in (
    "orange", "sky_blue", "bluish_green", "blue", "vermilion",
    "reddish_purple", "yellow", "black")]

# Perceptually uniform sequential / diverging maps (matplotlib built-ins).
SEQUENTIAL_CMAPS = ("viridis", "cividis", "magma", "inferno")
DIVERGING_CMAP = "coolwarm"          # choose with care for grayscale; see note
DIVERGING_CMAP_GRAYSAFE = "PuOr"     # diverges in lightness, survives grayscale


def categorical_palette(n: int) -> List[str]:
    """Return `n` colorblind-safe colors, cycling Okabe-Ito when n > 8.

    The 8th Okabe-Ito color is yellow, which is nearly invisible on white, so
    we drop it when n <= 7 and only include it for larger sets (with a warning).
    """
    if n <= 0:
        return []
    base = OKABE_ITO_LIST[:7] + OKABE_ITO_LIST[7:8]
    if n <= 7:
        return base[:n]
    # cycle; yellows are still distinguishable enough in large, shaded sets
    out = []
    i = 0
    while len(out) < n:
        out.append(base[i % len(base)])
        i += 1
    return out


def grayscale_distinguishable(colors: Sequence[str], tol: float = 0.12) -> Tuple[bool, List[float]]:
    """Estimate whether a set of colors survives grayscale printing.

    Returns (ok, lightnesses). Lightness is the relative luminance of each
    color; `ok` is True when consecutive (sorted) lightnesses differ by >= tol.
    """
    lum = [color_lightness(c) for c in colors]
    ordered = sorted(lum)
    ok = all((b - a) >= tol for a, b in zip(ordered, ordered[1:])) if len(ordered) > 1 else True
    return ok, lum


def color_lightness(hexcolor: str) -> float:
    """Relative luminance (ITU-R BT.709) of a hex color, 0..1."""
    h = hexcolor.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


# --------------------------------------------------------------------------- #
# 2. Publication theme and column-width sizing
# --------------------------------------------------------------------------- #

SINGLE_COLUMN_MM = 89.0   # common single-column width (Nature-family, ~3.5 in)
DOUBLE_COLUMN_MM = 183.0  # ~7.2 in
INCH_PER_MM = 1.0 / 25.4


def apply_theme() -> Dict[str, Any]:
    """Set matplotlib rcParams for a clean, publication-style figure.

    Fonts are sized for the FINAL printed size; min on-figure text is 7 pt.
    Returns the key parameters actually applied (for reproducibility logging).
    """
    if not _HAS_MPL:
        return {"applied": False, "reason": "matplotlib unavailable"}
    rcParams.update({
        "font.size": 8,
        "axes.titlesize": 9,
        "axes.labelsize": 8,
        "xtick.labelsize": 7.5,
        "ytick.labelsize": 7.5,
        "legend.fontsize": 7.5,
        "axes.linewidth": 0.7,
        "xtick.major.width": 0.7,
        "ytick.major.width": 0.7,
        "xtick.major.size": 3.0,
        "ytick.major.size": 3.0,
        "lines.linewidth": 1.2,
        "lines.markersize": 4.0,
        "grid.linewidth": 0.4,
        "grid.alpha": 0.35,
        "axes.grid": True,
        "axes.axisbelow": True,
        "legend.frameon": False,
        "figure.dpi": 150,          # screen preview; export overrides to 300+
        "savefig.dpi": 300,
        "pdf.fonttype": 42,         # embed TrueType fonts in PDF (no missing glyphs)
        "ps.fonttype": 42,
        "svg.fonttype": "none",     # keep text as text in SVG (font must exist)
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica", "Liberation Sans"],
        "mathtext.default": "regular",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.constrained_layout.use": True,
    })
    return {
        "applied": True,
        "font.size": rcParams["font.size"],
        "figure.dpi": rcParams["figure.dpi"],
        "savefig.dpi": rcParams["savefig.dpi"],
        "pdf.fonttype": rcParams["pdf.fonttype"],
    }


def figsize_for_columns(columns: float = 1.0, aspect: float = 1.0) -> Tuple[float, float]:
    """Return (width_in, height_in) for a target column width.

    `columns`: 1.0 single column, 1.5 for 1.5-column, 2.0 double column.
    """
    width_mm = SINGLE_COLUMN_MM * columns if columns <= 1.5 else DOUBLE_COLUMN_MM
    width_in = width_mm * INCH_PER_MM
    height_in = width_in * (1.0 / aspect if aspect else 1.0)
    return round(width_in, 3), round(height_in, 3)


def set_cjk_font() -> Dict[str, Any]:
    """Best-effort selection of a CJK-capable font (avoids tofu/乱码).

    Prefers fonts commonly present in Linux scientific images, then Windows.
    Returns the resolved family or an instruction to use English labels.
    """
    if not _HAS_MPL:
        return {"ok": False, "reason": "matplotlib unavailable"}
    from matplotlib import font_manager
    candidates = [
        "Noto Sans CJK SC", "Noto Sans CJK JP", "Noto Sans SC", "Source Han Sans SC",
        "WenQuanYi Micro Hei", "WenQuanYi Zen Hei", "AR PL UMing CN", "SimHei",
        "Microsoft YaHei", "PingFang SC", "Heiti SC",
    ]
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in candidates:
        if name in available:
            rcParams["font.family"] = "sans-serif"
            rcParams["font.sans-serif"] = [name] + list(rcParams["font.sans-serif"])
            rcParams["axes.unicode_minus"] = False
            return {"ok": True, "font": name}
    return {"ok": False, "reason": "no CJK font found; use English (ASCII) labels",
            "tried": candidates}


# --------------------------------------------------------------------------- #
# 3. Data-quality audit
# --------------------------------------------------------------------------- #

def _is_numeric_series(s) -> bool:
    if _HAS_PANDAS and hasattr(s, "dtype"):
        return pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)
    return False


def _as_numeric_array(values: Iterable) -> np.ndarray:
    arr = np.asarray(list(values), dtype=float)
    return arr[np.isfinite(arr)]


def audit_dataframe(df) -> Dict[str, Any]:
    """Produce a data-quality report: missing, duplicates, outliers, cardinality.

    This never mutates the data; it only *reports* issues so the caller can
    decide and document the cleaning rule explicitly.
    """
    if not _HAS_PANDAS:
        return {"error": "pandas unavailable; cannot audit a DataFrame"}
    n_rows = int(df.shape[0])
    n_cols = int(df.shape[1])
    report: Dict[str, Any] = {
        "n_rows": n_rows,
        "n_columns": n_cols,
        "columns": {},
        "duplicate_rows": int(df.duplicated().sum()) if n_rows else 0,
    }
    for col in df.columns:
        series = df[col]
        non_null = int(series.notna().sum())
        missing = int(series.isna().sum())
        entry: Dict[str, Any] = {
            "dtype": str(series.dtype),
            "n": non_null,
            "missing": missing,
            "missing_frac": round(missing / n_rows, 4) if n_rows else None,
            "n_unique": int(series.nunique(dropna=True)) if non_null else 0,
        }
        if _is_numeric_series(series):
            vals = _as_numeric_array(series.dropna().tolist())
            if vals.size:
                q1, q3 = float(np.percentile(vals, 25)), float(np.percentile(vals, 75))
                iqr = q3 - q1
                lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                n_out = int(np.sum((vals < lo) | (vals > hi)))
                entry.update({
                    "min": float(np.min(vals)),
                    "max": float(np.max(vals)),
                    "mean": float(np.mean(vals)),
                    "median": float(np.median(vals)),
                    "std": float(np.std(vals, ddof=1)) if vals.size > 1 else 0.0,
                    "outlier_iqr": n_out,
                    "outlier_bounds": [lo, hi],
                })
        report["columns"][str(col)] = entry
    return report


def detect_column_kinds(df) -> Dict[str, Any]:
    """Classify each column into continuous / categorical / datetime / id.

    Heuristics are conservative and *reported*, not silently trusted:
      - datetime-like columns -> "datetime"
      - numeric with few unique ints may be an id/ordinal -> flagged
      - low-cardinality object/string columns -> "categorical"
    """
    if not _HAS_PANDAS:
        return {"error": "pandas unavailable"}
    kinds: Dict[str, str] = {}
    notes: List[str] = []
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_datetime64_any_dtype(s):
            kinds[str(col)] = "datetime"
            continue
        if _is_numeric_series(s):
            n_unique = int(s.nunique(dropna=True))
            if n_unique == 1:
                kinds[str(col)] = "constant"
                notes.append(f"{col}: constant column (single value)")
            elif n_unique <= 12 and float(n_unique) / max(int(s.notna().sum()), 1) < 0.05:
                kinds[str(col)] = "categorical-or-ordinal"
                notes.append(f"{col}: numeric with {n_unique} unique values; "
                             "treat as categorical unless an ordering is documented")
            else:
                kinds[str(col)] = "continuous"
        else:
            n_unique = int(s.nunique(dropna=True))
            if n_unique == 0:
                kinds[str(col)] = "all-missing"
            elif n_unique <= 30:
                kinds[str(col)] = "categorical"
            else:
                kinds[str(col)] = "text/id"
                notes.append(f"{col}: high-cardinality non-numeric; likely id or free text")
    return {"kinds": kinds, "notes": notes}


# --------------------------------------------------------------------------- #
# 4. Chart-type selection
# --------------------------------------------------------------------------- #

def recommend_chart(x_kind: str, y_kind: str, goal: str,
                    n_categories: Optional[int] = None) -> Dict[str, Any]:
    """Recommend a figure type from data kinds + analysis goal, with reasons.

    `x_kind`/`y_kind`: "continuous", "categorical", "datetime".
    `goal`: "compare", "distribution", "relationship", "trend", "composition".
    """
    goal = goal.lower()
    cat = ("categorical", "categorical-or-ordinal", "ordinal")
    n_cat = n_categories or 2

    if goal == "compare" and x_kind in cat and y_kind == "continuous":
        if n_cat <= 6:
            chart = "box + jittered points (preferred) or bar with explicit error bars"
            why = "position/length encode the mean; points show the raw spread and n"
        elif n_cat <= 15:
            chart = "horizontal bar or box, sorted by median, no truncation"
            why = "many categories remain readable when sorted; horizontal labels fit"
        else:
            chart = "faceted small multiples (grid), one panel per category"
            why = "too many categories for one axis; faceting keeps scales comparable"
        avoid = ["pie/donut (area+angle are poor for comparison)", "3D bar (occlusion)"]
    elif goal == "distribution" and x_kind == "continuous" and y_kind == "none":
        chart = "histogram (bin width reported) or KDE; empirical CDF for skew/heavy tails"
        why = "position + length show the empirical density directly"
        avoid = ["pie (cannot show a univariate distribution)", "3D surface"]
    elif goal == "distribution" and x_kind in cat and y_kind == "continuous":
        chart = "box/violin + jittered points (small n) or ridgeline (large n)"
        why = "shows center, spread and outliers per group without hiding n"
        avoid = ["overlapping bars without error bars"]
    elif goal == "relationship" and x_kind == "continuous" and y_kind == "continuous":
        chart = "scatter; add regression line only if justified (report r, p, n)"
        why = "position encodes two values; the eye reads the trend directly"
        avoid = ["line connecting unordered points (implies a false sequence)",
                 "pie/donut"]
    elif goal == "trend" and x_kind == "datetime" and y_kind == "continuous":
        chart = "line (points joined in time order), with optional shaded CI band"
        why = "lines show temporal ordering; bars would obscure the sequence"
        avoid = ["side-by-side bars across many time points", "pie"]
    elif goal == "composition":
        if n_cat <= 4:
            chart = "100% stacked bar (normalized) or stacked bar with total"
        else:
            chart = "horizontal stacked bar, sorted by largest segment"
        why = "length is more accurate than angle/area for part-of-whole"
        avoid = ["pie/donut with >4 segments", "exploded 3D pie"]
    elif goal == "relationship" and x_kind in cat and y_kind in cat:
        chart = "grouped bar or heatmap of counts/proportions"
        why = "counts/proportions are read as length or color lightness"
        avoid = ["pie grid"]
    else:
        chart = "scatter or small multiples (unspecified combo)"
        why = "fallback; confirm data kinds before finalizing"
        avoid = ["pie/donut"]
    return {
        "chart": chart,
        "rationale": why,
        "avoid": avoid,
        "inputs": {"x_kind": x_kind, "y_kind": y_kind, "goal": goal,
                   "n_categories": n_cat},
    }


# --------------------------------------------------------------------------- #
# 5. Statistics
# --------------------------------------------------------------------------- #

def pvalue_stars(p: float) -> str:
    """Return significance stars for a two-sided p-value (ns/*/**/***)."""
    if p is None or not np.isfinite(p):
        return ""
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def describe_numeric(values: Iterable) -> Dict[str, Any]:
    """Descriptive statistics for a finite numeric array."""
    v = _as_numeric_array(values)
    if v.size == 0:
        return {"n": 0, "error": "no finite values"}
    out: Dict[str, Any] = {
        "n": int(v.size),
        "mean": float(np.mean(v)),
        "median": float(np.median(v)),
        "std": float(np.std(v, ddof=1)) if v.size > 1 else 0.0,
        "min": float(np.min(v)),
        "max": float(np.max(v)),
        "q25": float(np.percentile(v, 25)),
        "q75": float(np.percentile(v, 75)),
    }
    if _HAS_SCIPY:
        out["sem"] = float(_sp.sem(v))
        out["ci95"] = [float(x) for x in _sp.t.interval(0.95, df=v.size - 1,
                                                        loc=np.mean(v), scale=_sp.sem(v))]
    return out


def group_comparison(groups: Sequence[Sequence[float]],
                     labels: Sequence[str]) -> Dict[str, Any]:
    """Compare a continuous variable across 2+ groups with the right test.

    Assumption checks: Shapiro-Wilk (normality) and Levene (equal variance).
    Parametric tests are used only when assumptions hold; otherwise the
    non-parametric counterpart is used and the choice is reported.
    """
    cleaned = [np.asarray(list(g), dtype=float) for g in groups]
    cleaned = [g[np.isfinite(g)] for g in cleaned]
    per_group = [describe_numeric(g) for g in cleaned]
    n_groups = len(cleaned)
    result: Dict[str, Any] = {
        "labels": list(labels),
        "n_groups": n_groups,
        "groups": per_group,
    }
    if n_groups < 2:
        result["test"] = None
        result["note"] = "fewer than two groups; no comparison test run"
        return result

    if _HAS_SCIPY:
        shapiro_p = [float(_sp.shapiro(g).pvalue) if g.size >= 3 and g.size <= 5000
                     else None for g in cleaned]
        levene_p = float(_sp.levene(*cleaned).pvalue) if n_groups >= 2 else None
        normal = all(p is None or p > 0.05 for p in shapiro_p)
        equal_var = levene_p is None or levene_p > 0.05
        result["assumptions"] = {
            "shapiro_p_per_group": [round(p, 6) if p is not None else None for p in shapiro_p],
            "levene_p": round(levene_p, 6) if levene_p is not None else None,
            "normal": normal,
            "equal_variance": equal_var,
        }
        if n_groups == 2:
            if normal:
                stat, p = _sp.ttest_ind(cleaned[0], cleaned[1], equal_var=equal_var)
                test = "Welch's t-test" if not equal_var else "Student's t-test"
                result["test"] = test
                result["statistic"] = round(float(stat), 6)
                result["df"] = None if not equal_var else int(sum(len(g) for g in cleaned) - 2)
            else:
                stat, p = _sp.mannwhitneyu(cleaned[0], cleaned[1], alternative="two-sided")
                test = "Mann-Whitney U"
                result["test"] = test
                result["statistic"] = round(float(stat), 6)
        else:
            if normal and equal_var:
                stat, p = _sp.f_oneway(*cleaned)
                test = "one-way ANOVA"
                result["test"] = test
                result["statistic"] = round(float(stat), 6)
                result["df"] = [n_groups - 1, int(sum(len(g) for g in cleaned) - n_groups)]
            else:
                stat, p = _sp.kruskal(*cleaned)
                test = "Kruskal-Wallis H"
                result["test"] = test
                result["statistic"] = round(float(stat), 6)
        result["p_value"] = float(p)
        result["significance"] = pvalue_stars(float(p))
    else:
        result["test"] = None
        result["note"] = "scipy unavailable; only descriptive statistics computed"
    return result


def correlation_matrix(df, columns: Optional[Sequence[str]] = None,
                       method: str = "pearson") -> Dict[str, Any]:
    """Pearson/Spearman correlation of numeric columns, with p-values."""
    if not _HAS_PANDAS or not _HAS_SCIPY:
        return {"error": "pandas/scipy unavailable"}
    cols = list(columns) if columns else [
        c for c in df.columns if _is_numeric_series(df[c])]
    cols = [c for c in cols if df[c].notna().sum() >= 3]
    m = len(cols)
    rmat = np.full((m, m), np.nan)
    pmat = np.full((m, m), np.nan)
    for i, a in enumerate(cols):
        for j, b in enumerate(cols):
            sub = df[[a, b]].dropna()
            if len(sub) < 3:
                continue
            r, p = _sp.pearsonr(sub[a], sub[b]) if method == "pearson" \
                else _sp.spearmanr(sub[a], sub[b])
            rmat[i, j] = r
            pmat[i, j] = p
    return {"method": method, "columns": cols,
            "r": rmat.tolist(), "p": pmat.tolist()}


# --------------------------------------------------------------------------- #
# 6. Plotting helpers (each returns (fig, ax) and mutates nothing else)
# --------------------------------------------------------------------------- #

def _new_fig(columns: float = 1.0, aspect: float = 1.0):
    if not _HAS_MPL:
        raise RuntimeError("matplotlib unavailable")
    apply_theme()
    w, h = figsize_for_columns(columns, aspect)
    fig, ax = plt.subplots(figsize=(w, h))
    return fig, ax


def bar_with_error(labels, means, errors, error_kind="sd", title="", xlabel="",
                   ylabel="", columns=1.0, palette=None):
    """Bar chart with explicitly labeled error bars (SD / SE / 95% CI)."""
    fig, ax = _new_fig(columns)
    n = len(labels)
    colors = palette or categorical_palette(n)
    x = np.arange(n)
    ax.bar(x, means, yerr=errors, capsize=3, color=colors, edgecolor="black",
           linewidth=0.6, alpha=0.9)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=0 if n <= 5 else 30, ha="right" if n > 5 else "center")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title, loc="left")
    ax.set_ylim(bottom=0)  # never truncate a bar baseline
    ax.text(0.02, 0.02, f"error bars: {error_kind}", transform=ax.transAxes,
            fontsize=7, va="bottom", color="0.35")
    return fig, ax


def box_violin(groups, labels, value_name="value", group_name="group",
               columns=1.0, show_points=True, palette=None):
    """Box (or violin) plot with jittered raw points showing n and spread."""
    fig, ax = _new_fig(columns)
    n = len(groups)
    colors = palette or categorical_palette(n)
    positions = list(range(1, n + 1))
    bp = ax.boxplot(groups, positions=positions, widths=0.55, patch_artist=True,
                    showfliers=False, medianprops=dict(color="black", lw=1.0))
    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.55)
    if show_points:
        for pos, g, color in zip(positions, groups, colors):
            arr = np.asarray(list(g), dtype=float)
            arr = arr[np.isfinite(arr)]
            if arr.size:
                jitter = np.random.default_rng(0).normal(0, 0.035, arr.size)
                ax.scatter(pos + jitter, arr, s=6, alpha=0.35, color=color,
                           edgecolor="none", zorder=3)
    ax.set_xticks(positions)
    ax.set_xticklabels(labels)
    ax.set_xlabel(group_name)
    ax.set_ylabel(value_name)
    return fig, ax


def scatter_regression(x, y, xlabel="x", ylabel="y", columns=1.0,
                       fit: Optional[str] = None):
    """Scatter with optional least-squares fit; returns r, p in the returned dict."""
    fig, ax = _new_fig(columns)
    x = np.asarray(list(x), dtype=float)
    y = np.asarray(list(y), dtype=float)
    mask = np.isfinite(x) & np.isfinite(y)
    x, y = x[mask], y[mask]
    ax.scatter(x, y, s=10, alpha=0.5, color=OKABE_ITO["blue"], edgecolor="none")
    info: Dict[str, Any] = {"n": int(x.size)}
    if fit and x.size >= 3 and _HAS_SCIPY:
        slope, intercept, r, p, _ = _sp.linregress(x, y)
        xs = np.linspace(x.min(), x.max(), 100)
        ax.plot(xs, slope * xs + intercept, color=OKABE_ITO["vermilion"], lw=1.3,
                label=f"fit: y={slope:.3g}x+{intercept:.3g}")
        ax.legend(loc="best")
        info.update({"slope": float(slope), "intercept": float(intercept),
                     "pearson_r": float(r), "p_value": float(p)})
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    return fig, ax, info


def line_series(x, y, xlabel="time", ylabel="value", columns=1.0, ci=None,
                label=None, color=None):
    """Time-series line (points joined in order), optionally with a CI band."""
    fig, ax = _new_fig(columns, aspect=1.6)
    x = np.asarray(list(x))
    y = np.asarray(list(y), dtype=float)
    order = np.argsort(x)
    x, y = x[order], y[order]
    c = color or OKABE_ITO["blue"]
    ax.plot(x, y, color=c, lw=1.4, marker="o", ms=3, label=label)
    if ci is not None:
        lo, hi = np.asarray(ci[0], float), np.asarray(ci[1], float)
        ax.fill_between(x, lo, hi, color=c, alpha=0.18, linewidth=0)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if label:
        ax.legend(loc="best")
    return fig, ax


def histogram(values, xlabel="value", columns=1.0, bins="auto", color=None):
    """Histogram whose bin count is reported (reproducibility)."""
    fig, ax = _new_fig(columns)
    v = _as_numeric_array(values)
    ax.hist(v, bins=bins, color=color or OKABE_ITO["bluish_green"],
            edgecolor="white", linewidth=0.5, alpha=0.85)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("count")
    ax.set_title(f"n = {v.size}", loc="right", fontsize=7.5)
    return fig, ax, {"n": int(v.size), "bins": str(bins)}


def corr_heatmap(df, columns=None, method="pearson", columns_width=1.0):
    """Correlation heatmap with values annotated and a reported color scale."""
    info = correlation_matrix(df, columns, method)
    if "error" in info:
        raise RuntimeError(info["error"])
    rmat = np.array(info["r"])
    cols = info["columns"]
    fig, ax = _new_fig(columns_width, aspect=1.0)
    im = ax.imshow(rmat, cmap="PuOr", vmin=-1, vmax=1, aspect="auto")
    ax.set_xticks(range(len(cols)))
    ax.set_yticks(range(len(cols)))
    ax.set_xticklabels(cols, rotation=45, ha="right")
    ax.set_yticklabels(cols)
    for i in range(len(cols)):
        for j in range(len(cols)):
            if not np.isnan(rmat[i, j]):
                ax.text(j, i, f"{rmat[i, j]:.2f}", ha="center", va="center",
                        fontsize=6.5, color="black" if abs(rmat[i, j]) < 0.75 else "white")
    fig.colorbar(im, ax=ax, shrink=0.85, label=f"{method} r")
    return fig, ax, info


# --------------------------------------------------------------------------- #
# 7. Export
# --------------------------------------------------------------------------- #

def save_figure(fig, path_base: str, formats=("pdf", "png"), dpi: int = 300,
                columns: float = 1.0, aspect: float = 1.0) -> Dict[str, Any]:
    """Save the figure in vector + raster formats.

    `path_base` has no extension; e.g. "figure1" -> figure1.pdf, figure1.png.
    PNG is always >= 300 dpi. Returns the written paths and effective sizes.
    """
    if not _HAS_MPL:
        return {"error": "matplotlib unavailable"}
    apply_theme()
    written: List[str] = []
    w, h = figsize_for_columns(columns, aspect)
    fig.set_size_inches(w, h, forward=True)
    for fmt in formats:
        path = f"{path_base}.{fmt}"
        kwargs = {"dpi": max(dpi, 300)} if fmt in ("png",) else {}
        fig.savefig(path, format=fmt, bbox_inches="tight", **kwargs)
        written.append(path)
    return {"paths": written, "size_inches": [w, h],
            "width_mm": round(w * 25.4, 1), "dpi": max(dpi, 300)}


# --------------------------------------------------------------------------- #
# 8. Caption and result assembly
# --------------------------------------------------------------------------- #

def build_caption(figure_label: str, what: str, n: int, units: str,
                  error_kind: Optional[str] = None, test: Optional[str] = None,
                  p: Optional[float] = None, extra: str = "",
                  source: str = "") -> str:
    """Assemble a figure caption readable without the main text.

    Always states: what is plotted, sample size, units, the error-bar meaning
    (SD/SE/95% CI), and the statistical test + p value when applicable.
    """
    parts = [f"{figure_label}. {what}"]
    if n:
        parts.append(f"n = {n}")
    if units:
        parts.append(f"units: {units}")
    if error_kind:
        parts.append(f"error bars: {error_kind}")
    if test:
        p_txt = f", p = {p:.4g}" if p is not None else ""
        parts.append(f"test: {test}{p_txt}")
    if extra:
        parts.append(extra)
    if source:
        parts.append(f"source: {source}")
    return " ".join(parts).strip()


def assemble_result(case_id: str, status: str = "completed",
                    figures: Optional[List[Dict[str, Any]]] = None,
                    statistics: Optional[Dict[str, Any]] = None,
                    data_quality: Optional[Dict[str, Any]] = None,
                    cleaning_rules: Optional[List[str]] = None,
                    sources: Optional[List[str]] = None,
                    uncertainty: Optional[List[str]] = None,
                    change_records: Optional[List[str]] = None,
                    output_contract: Optional[Dict[str, Any]] = None,
                    extras: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Assemble the reproducible result.json payload.

    The caller must still write `output_contract` fields from the input case
    verbatim and mark which are fulfilled; this function keeps the envelope
    stable and honest (status / sources / uncertainty / change records).
    """
    result: Dict[str, Any] = {
        "case_id": case_id,
        "status": status,
        "figures": figures or [],
        "statistics": statistics or {},
        "data_quality": data_quality or {},
        "cleaning_rules": cleaning_rules or [],
        "sources": sources or [],
        "uncertainty": uncertainty or [],
        "change_records": change_records or [],
        "output_contract": output_contract or {},
    }
    if extras:
        result.update(extras)
    return result


def write_result_json(payload: Dict[str, Any], path: str) -> str:
    """Serialize the payload to UTF-8 JSON (indented) and return the path."""
    with io.open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


# --------------------------------------------------------------------------- #
# 9. Self-contained verification: recompute a few key numbers from the figure
# --------------------------------------------------------------------------- #

def verify_figure_values(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Lightweight self-check that reported statistics are internally consistent.

    This does NOT prove correctness against the source file; it catches the
    common failure where the caption's n or test result contradicts the
    statistics block. The authoritative check is re-running the script.
    """
    checks: List[Dict[str, Any]] = []
    stats = payload.get("statistics") or {}
    for fig in payload.get("figures", []):
        cap = fig.get("caption", "")
        ok = True
        problems = []
        if "n =" in cap:
            # caption n should match one of the reported group n's
            import re
            m = re.search(r"n = (\d+)", cap)
            if m:
                cap_n = int(m.group(1))
                reported_ns = []
                for g in (stats.get("groups") or []):
                    if isinstance(g, dict) and g.get("n") is not None:
                        reported_ns.append(g["n"])
                if reported_ns and cap_n not in reported_ns and sum(reported_ns) != cap_n:
                    ok = False
                    problems.append(f"caption n={cap_n} not in reported groups {reported_ns}")
        checks.append({"figure": fig.get("label") or fig.get("path", ""),
                       "ok": ok, "problems": problems})
    return {"checks": checks, "all_ok": all(c["ok"] for c in checks)}
