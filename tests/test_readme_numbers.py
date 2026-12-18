"""Fails if any number in the README results disagrees with the results files
the code wrote (results/summary.json and results/*.csv)."""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text()
S = json.loads((ROOT / "results" / "summary.json").read_text())


def fmt_int(n):
    return f"{int(n):,}"


# Headline claims, each tied to a summary key.
EXPECTED = {
    "rows": fmt_int(S["rows"]),
    "projects_all": fmt_int(S["projects_all"]),
    "projects_ee_only": fmt_int(S["projects_ee_only"]),
    "projects_with_bidder_rows": fmt_int(S["projects_with_bidder_rows"]),
    "projects_alt_or_ab_with_bids": f"{S['projects_alt_or_ab_with_bids']} use alternate",
    "projects_clean": fmt_int(S["projects_clean"]),
    "projects_multi": fmt_int(S["projects_multi"]),
    "projects_single_bidder": f"{S['projects_single_bidder']} with one",
    "line_sum_mismatch_bids": f"Only {S['line_sum_mismatch_bids']} of {fmt_int(S['bidder_bids_clean'])} bids ({S['line_sum_mismatch_pct']}%)",
    "low_flag_disagree": f"all but {S['low_flag_disagree']} of {fmt_int(S['projects_multi'])}",
    "gap_median_pct": f"second bid is {S['gap_median_pct']}%",
    "gap_shares": f"under 1% in {S['gap_under_1pct_share']}% of lettings, under 2% in {S['gap_under_2pct_share']}%, and under 5% in {S['gap_under_5pct_share']}%",
    "lines_under_25": f"{S['lines_under_25pct_ee_share']}% of all bid lines",
    "flip_25": f"{S['flip_n_at_25']} of {fmt_int(S['projects_multi'])} lettings ({S['flip_pct_at_25']}%)",
    "flip_10_50": f"{S['flip_pct_at_10']}% with a 10% cutoff and {S['flip_pct_at_50']}% with a 50% cutoff",
    "flip_tight": f"flips {S['flip_pct_at_25_gap_under_2']}% of awards",
    "flip_wide": f"it flips {S['flip_pct_at_25_gap_over_10']}%",
    "flipped_gap": f"median gap was {S['flipped_median_gap_pct']}%",
    "flipped_plug": f"median {S['flipped_median_low_plug_pct']}% of its bid",
    "low_vs_ee": (f"{S['low_vs_ee_median_2_bidders'] * 100:.1f}% of the engineer's estimate with two bidders and "
                  f"{S['low_vs_ee_median_9plus'] * 100:.1f}% with nine or more ({S['low_vs_ee_median_all'] * 100:.1f}% overall)"),
    "dates": f"{S['let_date_min']} to {S['let_date_max']}",
}


def test_headline_numbers_match_summary():
    missing = {k: v for k, v in EXPECTED.items() if v not in README}
    assert not missing, f"README out of date: {missing}"


def test_bidder_table_matches_csv():
    with open(ROOT / "results" / "by_bidder_count.csv") as f:
        for r in csv.DictReader(f):
            row = (f"| {r['bidder_bucket']} | {fmt_int(r['projects'])} | {r['median_gap_pct']}% | "
                   f"{r['flip_pct_at_25']}% | {r['median_low_vs_ee']} |")
            assert row in README, f"table row missing or wrong: {row}"


def test_flip_trend_sentence_matches_csv():
    with open(ROOT / "results" / "by_bidder_count.csv") as f:
        rows = {r["bidder_bucket"]: r for r in csv.DictReader(f)}
    s = f"from {rows['2']['flip_pct_at_25']}% with two bidders to {rows['9+']['flip_pct_at_25']}% with nine or more"
    assert s in README


def test_every_results_percent_is_backed():
    """Every percent in the Results section is a known output or a fixed cutoff."""
    sec = README.split("## Results", 1)[1].split("## What it means", 1)[0]
    allowed = {"1", "2", "5", "10", "25", "50", "0.01"}
    vals = [v for v in S.values() if isinstance(v, (int, float))]
    allowed |= {f"{v}" for v in vals}
    allowed |= {f"{v * 100:.1f}" for v in vals if isinstance(v, float) and v < 2}
    for p in (ROOT / "results").glob("*.csv"):
        with open(p) as f:
            for r in csv.DictReader(f):
                allowed |= set(r.values())
    found = re.findall(r"(\d+(?:\.\d+)?)%", sec)
    bad = [x for x in found if x not in allowed]
    assert not bad, f"unbacked percents in README: {bad}"
