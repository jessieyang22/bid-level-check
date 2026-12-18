"""Bid leveling check on TxDOT public bid tabulations.

Reads the raw item-level bid tab CSV (every bidder, every line item, plus
TxDOT's engineer's estimate) and writes aggregate results to results/.

Questions
1. Do line items add up to each bidder's stated total?
2. How close is the low bid to the second bid?
3. If you level every bidder by raising line items priced far under the
   engineer's estimate up to that estimate (a "plug"), how often does the
   low bidder change?
4. How does the low bid compare to the engineer's estimate as the number
   of bidders grows?

Every output is aggregate (by bidder count, district, or project type).
No output names a contractor.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "txdot_bid_tabs.csv"
OUT = ROOT / "results"

PLUG_THRESHOLDS = (0.10, 0.25, 0.50)
MAIN_THRESHOLD = 0.25
LINE_SUM_TOL_ABS = 1.00      # dollars
LINE_SUM_TOL_REL = 0.0001    # 0.01% of total

USECOLS = [
    "project_id", "project_actual_let_date", "project_type", "district_division",
    "vendor_name", "bid_submit_sequence_number", "bid_rank_sequence_number",
    "low_bidder_flag", "bid_total_amount", "sealed_engineer_s_estimate",
    "bid_item_sequence_number", "bid_item_quantity", "bid_item_unit_price_amount",
    "engineer_s_estimate_unit", "alternative_bid_code", "a_b_engineer_s_estimate_amount",
]


def load(path: Path = RAW) -> pd.DataFrame:
    head = pd.read_csv(path, nrows=0).columns
    cols = [c for c in USECOLS if c in head]
    df = pd.read_csv(path, usecols=cols, dtype=str, low_memory=False)
    for c in USECOLS:
        if c not in df.columns:
            df[c] = np.nan
    for c in ["bid_total_amount", "sealed_engineer_s_estimate", "bid_item_quantity",
              "bid_item_unit_price_amount", "engineer_s_estimate_unit",
              "a_b_engineer_s_estimate_amount"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["is_ee"] = (df["bid_rank_sequence_number"].astype(str).str.upper() == "EE") | (
        df["vendor_name"].astype(str).str.contains("Engineer's Estimate", case=False, regex=False))
    df["bidder"] = df["vendor_name"].astype(str) + "#" + df["bid_submit_sequence_number"].astype(str)
    df["low_bidder_flag"] = df["low_bidder_flag"].astype(str).str.lower().eq("true")
    return df


def split_projects(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Mark projects with A+B or alternate bid items. Those are set aside
    because the low bidder there is not simply the lowest dollar total."""
    alt = df.groupby("project_id").apply(
        lambda g: g["alternative_bid_code"].notna().any() or g["a_b_engineer_s_estimate_amount"].fillna(0).gt(0).any(),
        include_groups=False,
    )
    return df, alt


def bidder_totals(df: pd.DataFrame) -> pd.DataFrame:
    b = df[~df["is_ee"]].copy()
    b["line"] = b["bid_item_quantity"] * b["bid_item_unit_price_amount"]
    g = b.groupby(["project_id", "bidder"]).agg(
        stated_total=("bid_total_amount", "first"),
        line_sum=("line", "sum"),
        low_flag=("low_bidder_flag", "max"),
        n_items=("bid_item_sequence_number", "nunique"),
        project_type=("project_type", "first"),
        district=("district_division", "first"),
        let_date=("project_actual_let_date", "first"),
    ).reset_index()
    ee = df[df["is_ee"]].groupby("project_id")["bid_total_amount"].first().rename("ee_total")
    return g.join(ee, on="project_id")


def line_sum_mismatch(t: pd.DataFrame) -> pd.Series:
    diff = (t["line_sum"] - t["stated_total"]).abs()
    tol = np.maximum(LINE_SUM_TOL_ABS, LINE_SUM_TOL_REL * t["stated_total"].abs())
    return diff > tol


def plug_flip(items: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """items has project_id, bidder, qty, unit, ee_unit, stated_total.
    For each bidder, any line priced below threshold * EE unit price is
    raised to the EE unit price. Returns per-project original and leveled
    low bidder."""
    it = items.copy()
    under = (it["ee_unit"] > 0) & (it["unit"] < threshold * it["ee_unit"])
    it["plug"] = np.where(under, (it["ee_unit"] - it["unit"]) * it["qty"], 0.0)
    it["plug_line"] = under
    per = it.groupby(["project_id", "bidder"]).agg(
        stated_total=("stated_total", "first"), plug=("plug", "sum"),
        n_plug_lines=("plug_line", "sum")).reset_index()
    per["leveled"] = per["stated_total"] + per["plug"]
    rows = []
    for pid, g in per.groupby("project_id", sort=False):
        orig = g.loc[g["stated_total"].idxmin()]
        lev = g.loc[g["leveled"].idxmin()]
        rows.append({
            "project_id": pid,
            "orig_low": orig["bidder"],
            "leveled_low": lev["bidder"],
            "flipped": orig["bidder"] != lev["bidder"],
            "low_plug_share": orig["plug"] / orig["stated_total"] if orig["stated_total"] else np.nan,
            "low_has_plug": orig["n_plug_lines"] > 0,
        })
    return pd.DataFrame(rows)


def pct(x: float) -> float:
    return round(100.0 * float(x), 1)


def run(path: Path = RAW, out: Path = OUT) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    df = load(path)
    _, alt = split_projects(df)
    tot = bidder_totals(df)
    nb = tot.groupby("project_id")["bidder"].nunique().rename("n_bidders")
    tot = tot.join(nb, on="project_id").join(alt.rename("alt_or_ab"), on="project_id")

    summary: dict = {}
    summary["rows"] = int(len(df))
    summary["projects_all"] = int(df["project_id"].nunique())
    let = pd.to_datetime(df["project_actual_let_date"], errors="coerce")
    summary["let_date_min"] = str(let.min().date())
    summary["let_date_max"] = str(let.max().date())
    summary["projects_alt_or_ab"] = int(alt.sum())
    with_bids = set(df.loc[~df["is_ee"], "project_id"].unique())
    summary["projects_with_bidder_rows"] = len(with_bids)
    summary["projects_ee_only"] = int(summary["projects_all"] - len(with_bids))
    summary["projects_alt_or_ab_with_bids"] = int(alt[alt.index.isin(with_bids)].sum())

    base = tot[(~tot["alt_or_ab"]) & tot["stated_total"].gt(0)].copy()
    summary["bidder_bids_clean"] = int(len(base))
    summary["projects_clean"] = int(base["project_id"].nunique())

    # 1. line items vs stated total
    mm = line_sum_mismatch(base)
    summary["line_sum_mismatch_bids"] = int(mm.sum())
    summary["line_sum_mismatch_pct"] = pct(mm.mean())

    multi = base[base["n_bidders"] >= 2].copy()
    summary["projects_multi"] = int(multi["project_id"].nunique())
    summary["projects_single_bidder"] = int(base.loc[base["n_bidders"] == 1, "project_id"].nunique())

    # flag vs own minimum
    own_min = multi.loc[multi.groupby("project_id")["stated_total"].idxmin(), ["project_id", "bidder"]]
    flagged = multi[multi["low_flag"]].groupby("project_id")["bidder"].first()
    cmp = own_min.set_index("project_id")["bidder"].to_frame("min_bidder").join(flagged.rename("flag_bidder"))
    has_flag = cmp["flag_bidder"].notna()
    summary["projects_with_low_flag"] = int(has_flag.sum())
    summary["low_flag_disagree"] = int((cmp.loc[has_flag, "flag_bidder"] != cmp.loc[has_flag, "min_bidder"]).sum())

    # 2. gap first to second
    def gap(g: pd.DataFrame) -> float:
        s = np.sort(g["stated_total"].values)
        return (s[1] - s[0]) / s[0]
    gaps = multi.groupby("project_id").apply(gap, include_groups=False)
    summary["gap_median_pct"] = pct(gaps.median())
    summary["gap_under_1pct_share"] = pct((gaps < 0.01).mean())
    summary["gap_under_2pct_share"] = pct((gaps < 0.02).mean())
    summary["gap_under_5pct_share"] = pct((gaps < 0.05).mean())

    # 3. plug leveling
    b = df[~df["is_ee"] & df["project_id"].isin(multi["project_id"].unique())].copy()
    b["ee_u"] = b["engineer_s_estimate_unit"]
    items = pd.DataFrame({
        "project_id": b["project_id"], "bidder": b["bidder"],
        "qty": b["bid_item_quantity"].fillna(0), "unit": b["bid_item_unit_price_amount"].fillna(0),
        "ee_unit": b["ee_u"].fillna(0), "stated_total": b["bid_total_amount"],
    })
    summary["item_lines_multi"] = int(len(items))
    under25 = (items["ee_unit"] > 0) & (items["unit"] < MAIN_THRESHOLD * items["ee_unit"])
    summary["lines_under_25pct_ee_share"] = pct(under25.mean())

    flip_rows = []
    for th in PLUG_THRESHOLDS:
        f = plug_flip(items, th)
        key = f"{int(th * 100)}"
        summary[f"flip_pct_at_{key}"] = pct(f["flipped"].mean())
        summary[f"flip_n_at_{key}"] = int(f["flipped"].sum())
        summary[f"low_has_plug_pct_at_{key}"] = pct(f["low_has_plug"].mean())
        flip_rows.append({"threshold_of_ee": th, "projects": len(f), "flipped": int(f["flipped"].sum()),
                          "flip_pct": pct(f["flipped"].mean()),
                          "low_bid_has_plug_line_pct": pct(f["low_has_plug"].mean())})
        if th == MAIN_THRESHOLD:
            main = f.set_index("project_id")
    pd.DataFrame(flip_rows).to_csv(out / "flip_by_threshold.csv", index=False)

    # flip by bidder count and by gap bucket (aggregate only)
    proj = multi.groupby("project_id").agg(n_bidders=("n_bidders", "first"), project_type=("project_type", "first"),
                                           district=("district", "first"),
                                           low=("stated_total", "min"), ee_total=("ee_total", "first"))
    proj = proj.join(gaps.rename("gap")).join(main[["flipped", "low_plug_share"]])
    proj["bidder_bucket"] = pd.cut(proj["n_bidders"], [1, 2, 3, 5, 8, 1000], labels=["2", "3", "4-5", "6-8", "9+"])
    proj["gap_bucket"] = pd.cut(proj["gap"], [-1e-9, 0.01, 0.02, 0.05, 0.10, 1e9],
                                labels=["<1%", "1-2%", "2-5%", "5-10%", "10%+"])
    proj["low_vs_ee"] = proj["low"] / proj["ee_total"]

    by_n = proj.groupby("bidder_bucket", observed=True).agg(
        projects=("gap", "size"), median_gap_pct=("gap", lambda s: pct(s.median())),
        flip_pct_at_25=("flipped", lambda s: pct(s.mean())),
        median_low_vs_ee=("low_vs_ee", lambda s: round(float(s.median()), 3))).reset_index()
    by_n.to_csv(out / "by_bidder_count.csv", index=False)
    by_gap = proj.groupby("gap_bucket", observed=True).agg(
        projects=("gap", "size"), flip_pct_at_25=("flipped", lambda s: pct(s.mean()))).reset_index()
    by_gap.to_csv(out / "flip_by_gap.csv", index=False)
    by_type = proj.groupby("project_type").agg(
        projects=("gap", "size"), median_gap_pct=("gap", lambda s: pct(s.median())),
        flip_pct_at_25=("flipped", lambda s: pct(s.mean()))).reset_index().sort_values("projects", ascending=False)
    by_type.to_csv(out / "by_project_type.csv", index=False)
    by_dist = proj.groupby("district").agg(
        projects=("gap", "size"), flip_pct_at_25=("flipped", lambda s: pct(s.mean()))).reset_index()
    by_dist.to_csv(out / "by_district.csv", index=False)

    fl = proj[proj["flipped"] == True]  # noqa: E712
    summary["flipped_median_low_plug_pct"] = pct(fl["low_plug_share"].median())
    summary["flipped_median_gap_pct"] = pct(fl["gap"].median())
    tight = proj["gap"] < 0.02
    summary["flip_pct_at_25_gap_under_2"] = pct(proj.loc[tight, "flipped"].mean())
    summary["flip_pct_at_25_gap_over_10"] = pct(proj.loc[proj["gap"] >= 0.10, "flipped"].mean())
    summary["low_vs_ee_median_2_bidders"] = float(by_n.loc[by_n["bidder_bucket"] == "2", "median_low_vs_ee"].iloc[0])
    summary["low_vs_ee_median_9plus"] = float(by_n.loc[by_n["bidder_bucket"] == "9+", "median_low_vs_ee"].iloc[0])
    summary["low_vs_ee_median_all"] = round(float(proj["low_vs_ee"].median()), 3)

    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else RAW
    s = run(p)
    print(json.dumps(s, indent=2))
