import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import analyze  # noqa: E402


def items(rows):
    return pd.DataFrame(rows, columns=["project_id", "bidder", "qty", "unit", "ee_unit", "stated_total"])


def test_plug_flips_like_the_hvac_example():
    # Bidder B is low only because one line is priced at ~0 vs the estimate.
    rows = [
        ("P1", "A", 1, 400_000, 380_000, 412_800), ("P1", "A", 1, 12_800, 20_000, 412_800),
        ("P1", "B", 1, 398_500, 380_000, 398_500), ("P1", "B", 1, 0, 20_000, 398_500),
    ]
    f = analyze.plug_flip(items(rows), 0.25)
    assert bool(f.loc[0, "flipped"]) is True
    assert f.loc[0, "orig_low"] == "B" and f.loc[0, "leveled_low"] == "A"


def test_no_flip_when_nothing_underpriced():
    rows = [
        ("P1", "A", 10, 100, 100, 1000), ("P1", "B", 10, 110, 100, 1100),
    ]
    f = analyze.plug_flip(items(rows), 0.25)
    assert not f["flipped"].any()
    assert not f["low_has_plug"].any()


def test_plug_applies_to_every_bidder():
    # Both bidders zero out the same line, so leveling keeps A on top.
    rows = [
        ("P1", "A", 1, 100, 100, 100), ("P1", "A", 1, 0, 50, 100),
        ("P1", "B", 1, 120, 100, 120), ("P1", "B", 1, 0, 50, 120),
    ]
    f = analyze.plug_flip(items(rows), 0.25)
    assert not f["flipped"].any()


def test_line_sum_mismatch_tolerance():
    t = pd.DataFrame({"line_sum": [1000.0, 1000.5, 1100.0], "stated_total": [1000.0, 1000.0, 1000.0]})
    assert list(analyze.line_sum_mismatch(t)) == [False, False, True]


def test_pct_rounds_to_one_decimal():
    assert analyze.pct(0.12345) == 12.3
