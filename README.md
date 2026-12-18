# bid-level-check

How often does leveling bids change who is actually low? A test on 3,761 real public construction lettings with every bidder's line items.

## The startup

[FlowManual](https://flowmanual.com/) (YC Summer 2026, San Francisco) builds AI estimating, bidding, and purchasing software for general and MEP contractors ([YC profile](https://www.ycombinator.com/companies/flowmanual)). One of its features is bid leveling. It compares subcontractor bids by scope, flags gaps, and adds a plug so the bids are comparable. The example on its homepage is an HVAC package where Bidder B left out controls. Adding a $22,000 plug to Bidder B's $398,500 bid makes Bidder A ($412,800) the real low bid.

## The question

Private sub bids are not public, so there is no open dataset of GC bid leveling. Public owners do publish full bid tabs, though. The Texas Department of Transportation posts every bidder's unit price on every line item, next to its own engineer's estimate, on [data.texas.gov](https://data.texas.gov/d/de7b-7dna). That lets me ask the leveling question on real money at scale.

If you treat any line priced far under the engineer's estimate as a possible scope gap and plug it up to the estimate for every bidder, how often does the low bidder change?

## What I built

- `src/fetch.sh` pulls the full TxDOT Bid Tabulations table (1,042,744 item rows, lettings from 2024-09-06 to 2026-12-17).
- `src/analyze.py` separates the engineer's estimate rows from bidder rows, removes lettings with alternate or A+B (cost plus time) bidding, and rebuilds each bidder's total from its line items. Then it levels every bidder with the same plug rule and re-ranks.
- `tests/` holds unit tests for the plug logic (including a copy of the HVAC example) and a check that every number in this README matches the results files the code wrote.

Every output is aggregate, by bidder count, district, project type, or gap size. No output names a contractor.

## Results

Data. 7,814 lettings are in the table. 3,667 of them carry only the engineer's estimate and no bidder rows. Of the 4,147 with bids, 60 use alternate or A+B bidding. That leaves 4,087 clean lettings, 3,761 of them with two or more bidders and 326 with one.

1. **Line items add up.** Only 27 of 18,673 bids (0.1%) have line items that don't sum to the stated total within $1 or 0.01%. The flagged low bidder matches the lowest total in all but 15 of 3,761 lettings.
2. **Low bids are close.** The median gap between the low bid and the second bid is 7.6%. The gap is under 1% in 9.7% of lettings, under 2% in 17.5%, and under 5% in 37.5%.
3. **Leveling flips a lot of awards.** 5.5% of all bid lines are priced under 25% of the engineer's estimate. Plugging those lines up to the estimate for every bidder changes the low bidder in 576 of 3,761 lettings (15.3%). The rate is 11.1% with a 10% cutoff and 21.8% with a 50% cutoff.
4. **Flips concentrate where the race is tight.** When the low and second bids are within 2%, leveling flips 28.0% of awards. When the gap is 10% or more, it flips 8.8%. In the flipped lettings the median gap was 3.9%, while the low bidder's plugged lines added up to a median 18.6% of its bid.
5. **More bidders, lower prices, more fragile rankings.** The median low bid is 97.2% of the engineer's estimate with two bidders and 82.8% with nine or more (91.7% overall). The flip rate climbs from 5.4% with two bidders to 29.2% with nine or more.

| Bidders | Lettings | Median gap, low vs 2nd | Flip rate at 25% cutoff | Median low bid / estimate |
|---|---|---|---|---|
| 2 | 687 | 11.1% | 5.4% | 0.972 |
| 3 | 676 | 9.2% | 10.7% | 0.946 |
| 4-5 | 1,115 | 7.5% | 14.6% | 0.902 |
| 6-8 | 934 | 6.3% | 21.6% | 0.864 |
| 9+ | 349 | 5.7% | 29.2% | 0.828 |

More tables are in `results/` (by district, project type, gap size, and cutoff).

## What it means for leveling tools

The ranking on the bid form often rests on a few lines. In about one in seven lettings, the winner is decided by lines priced at a fraction of the owner's estimate. A leveling tool that only compares totals would miss that, and one that flags the low-priced lines and shows the leveled ranking next to the raw ranking would catch it. The tight-gap result also gives a simple triage rule, which is to look hardest at line items when the top two bids are within a few percent.

## Limits

- This is heavy civil, unit-price public bidding. FlowManual's main workflow is GC and MEP sub-bid leveling, where gaps come from scope left out of a lump-sum quote. The TxDOT data is an analog for that workflow, not the same thing.
- In a unit-price contract the owner pays for actual quantities, so a line priced near zero is often a bet that the quantity will come in lower. That is not a missing scope. The plug here measures how much of the ranking rests on those lines. It does not say the leveled bidder would have been cheaper in the end.
- The engineer's estimate is TxDOT's number and can be wrong itself.
- Flip rates rise with bidder count partly by construction, because more bidders give more chances for someone else to come out on top after leveling.
- 3,667 lettings in the table had no bidder rows, so they are left out.

## How to run

```
/opt/homebrew/bin/python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
sh src/fetch.sh                 # about 0.5 GB
.venv/bin/python src/analyze.py # writes results/
.venv/bin/python -m pytest -q   # logic tests plus the README-numbers check
```

## Source and license

TxDOT Bid Tabulations, data.texas.gov dataset `de7b-7dna`, public record from the Texas Department of Transportation. The raw file is not committed. Run `src/fetch.sh` to pull it. Code is MIT licensed.
