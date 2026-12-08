"""
merge_monthly.py
================
Step 0 - merge the 7 monthly SDOT downloads into one file.

Each file in data/raw/parking_by_month/ came from a SoQL query on the City of
Seattle's Socrata Open Data API (dataset 7c2e-uany): Uptown + Uptown Triangle,
5-10 PM, averaged per day x block face. See README.md for the exact links.

Output: data/raw/parking_uptown_2025.csv

Usage (from the repo root):
    python src/merge_monthly.py
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MONTHLY = ROOT / "data" / "raw" / "parking_by_month"
OUT = ROOT / "data" / "raw" / "parking_uptown_2025.csv"


def main() -> None:
    files = sorted(MONTHLY.glob("parking_2025_*.csv"))
    if not files:
        raise SystemExit(f"No monthly files in {MONTHLY}")
    frames = []
    for f in files:
        df = pd.read_csv(f)
        print(f"{f.name}: {len(df):,} rows")
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    df["day"] = pd.to_datetime(df["day"]).dt.strftime("%Y-%m-%d")
    before = len(df)
    df = df.drop_duplicates(["day", "sourceelementkey"]).sort_values(["day", "sourceelementkey"])
    print(f"Merged {len(files)} files: {len(df):,} rows "
          f"({before - len(df)} duplicates removed), {df['day'].nunique()} days, "
          f"{df['sourceelementkey'].nunique()} block faces")
    df.to_csv(OUT, index=False)
    print(f"Saved: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
