#!/bin/sh
# Pulls the full TxDOT Bid Tabulations table (data.texas.gov dataset de7b-7dna,
# about 1M item-level rows, about 0.5 GB) into data/raw/. Public data, no key needed.
set -e
cd "$(dirname "$0")/.."
mkdir -p data/raw
curl -s -o data/raw/txdot_bid_tabs.csv "https://data.texas.gov/resource/de7b-7dna.csv?\$limit=2000000"
wc -l data/raw/txdot_bid_tabs.csv
