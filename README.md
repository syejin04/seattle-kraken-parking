# Kraken Game Nights and Uptown Parking

Do Seattle Kraken home games raise paid street-parking demand and revenue around Climate Pledge Arena, and how far does the effect reach?

NHL case study for the AACUW data club team project *How Do Seattle's Sports Affect Its Economy?* (University of Washington, Autumn 2026).

## Results

| | |
|---|---|
| Paid occupancy, Uptown, 5–10 PM | **44.5%** on game nights vs. **25.4%** on non-game nights (1.8×, +19 pp) |
| Same-weekday comparison | +16.6 pp; 32 of 34 games above their weekday's average |
| Game night vs. occupancy | r = 0.64 (point-biserial), Welch t-test p < 0.001 |
| Where demand lands | Largest lift 400–600 m from the arena (+27 pp); curbs right beside it go nearly empty |
| Distance vs. lift | r = 0.19 across 127 block faces; r = 0.01 beyond 200 m |
| Extra city parking revenue (rough) | ~$8,500 per game, ~$290K across 2025 |

All numbers are in [`output/summary.txt`](output/summary.txt).

![Game nights vs. non-game nights](output/fig1_gameday_vs_nongame.png)
![Map of game-night lift around the arena](output/fig4_map_bonus.png)
![Distance vs. lift](output/fig3_lift_by_distance.png)

## Study design

- **Sample:** 34 Kraken home games vs. 112 non-game nights in the 2025 parts of two seasons (Jan–Apr, Oct–Dec).
- **Area:** Uptown only, 131 block faces. Uptown is paid 5–10 PM on both game and normal nights; Uptown Triangle's normal paid hours end at 6 PM, so it is excluded.
- **Excluded days:** off-season, US federal holidays, Sundays (free parking, no records), and 11 other large arena events (concerts, PWHL games).
- **Home games:** 41 in 2025 → minus 2 holiday and 4 Sunday games → 35 → minus Nov 26 (no Uptown parking records) → 34.
- **Distance:** straight-line (haversine) from the arena to each block face.
- **Revenue:** paid cars × 5 h × hourly rate; game nights at SDOT event rates (≈ $6/h for a 3-hour stay: $4, $4, $10), other nights at the normal rate ($2/h).

## Repository layout

```
src/
  merge_monthly.py           # Step 0: merge the 7 monthly downloads
  build_game_calendar.py     # Step 1: label every 2025 day (home_game / control / exclude)
  kraken_parking_analysis.py # Step 2: analysis, charts, summary
data/
  raw/                       # downloaded or hand-built inputs
  processed/                 # game calendar made by step 1
output/                      # charts, summary.txt / summary.json, result tables
```

## How to run

```bash
pip install -r requirements.txt
python src/merge_monthly.py
python src/build_game_calendar.py --other-events data/raw/cpa_other_events_2025.csv
python src/kraken_parking_analysis.py
```

The charts use the DM Sans font if it is installed; otherwise Matplotlib falls back to its default font.

## Data sources

| File | Source |
|---|---|
| `data/raw/parking_by_month/*.csv` | City of Seattle (SDOT), [2025 Paid Parking Occupancy](https://data.seattle.gov/d/7c2e-uany), via SoQL queries (below) |
| `data/raw/blockface_locations.csv` | Same dataset, one day of records for block-face locations ([query](https://data.seattle.gov/resource/7c2e-uany.csv?$select=sourceelementkey%2C%20blockfacename%2C%20paidparkingarea%2C%20location&$where=paidparkingarea%20in%28%27Uptown%27%2C%27Uptown%20Triangle%27%29%20AND%20occupancydatetime%20between%20%272025-03-04T08%3A00%3A00%27%20and%20%272025-03-04T20%3A00%3A00%27&$limit=50000)) |
| `data/raw/uptown_blockface_rates.csv` | Uptown rows of the SDOT [Blockface Inventory](https://catalog.data.gov/dataset/blockface-space-inventory) (the full file is 12 MB and not stored here) |
| `data/raw/kraken_2024_25.csv`, `kraken_2025_26.csv` | Hockey-Reference, [2024–25](https://www.hockey-reference.com/teams/SEA/2025_games.html) and [2025–26](https://www.hockey-reference.com/teams/SEA/2026_games.html) Schedule & Results (Share & Export → CSV) |
| `data/raw/cpa_other_events_2025.csv` | Compiled by hand from concertarchives.org, thepwhl.com, jambase.com, phish.com |
| Event parking rates | SDOT, [On-Street Event Parking around the Climate Pledge Arena](https://seattle.gov/transportation/projects-and-programs/programs/parking-program/event-parking) |

### Parking data queries

The raw parking data is minute-level for all of Seattle. Each monthly file was downloaded by opening a SoQL query on the City's Socrata Open Data API in a browser. Each query keeps Uptown and Uptown Triangle, 5–10 PM, and averages per day × block face:

- `parking_2025_01.csv`: [link](https://data.seattle.gov/resource/7c2e-uany.csv?$select=date_trunc_ymd%28occupancydatetime%29%20AS%20day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea%2C%20avg%28paidoccupancy%29%20AS%20avg_occ%2C%20max%28parkingspacecount%29%20AS%20spaces&$where=paidparkingarea%20in%28%27Uptown%27%2C%27Uptown%20Triangle%27%29%20AND%20occupancydatetime%20between%20%272025-01-01T00%3A00%3A00%27%20and%20%272025-01-31T23%3A59%3A59%27%20AND%20date_extract_hh%28occupancydatetime%29%20between%2017%20and%2021&$group=day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea&$limit=50000)
- `parking_2025_02.csv`: [link](https://data.seattle.gov/resource/7c2e-uany.csv?$select=date_trunc_ymd%28occupancydatetime%29%20AS%20day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea%2C%20avg%28paidoccupancy%29%20AS%20avg_occ%2C%20max%28parkingspacecount%29%20AS%20spaces&$where=paidparkingarea%20in%28%27Uptown%27%2C%27Uptown%20Triangle%27%29%20AND%20occupancydatetime%20between%20%272025-02-01T00%3A00%3A00%27%20and%20%272025-02-28T23%3A59%3A59%27%20AND%20date_extract_hh%28occupancydatetime%29%20between%2017%20and%2021&$group=day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea&$limit=50000)
- `parking_2025_03.csv`: [link](https://data.seattle.gov/resource/7c2e-uany.csv?$select=date_trunc_ymd%28occupancydatetime%29%20AS%20day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea%2C%20avg%28paidoccupancy%29%20AS%20avg_occ%2C%20max%28parkingspacecount%29%20AS%20spaces&$where=paidparkingarea%20in%28%27Uptown%27%2C%27Uptown%20Triangle%27%29%20AND%20occupancydatetime%20between%20%272025-03-01T00%3A00%3A00%27%20and%20%272025-03-31T23%3A59%3A59%27%20AND%20date_extract_hh%28occupancydatetime%29%20between%2017%20and%2021&$group=day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea&$limit=50000)
- `parking_2025_04.csv`: [link](https://data.seattle.gov/resource/7c2e-uany.csv?$select=date_trunc_ymd%28occupancydatetime%29%20AS%20day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea%2C%20avg%28paidoccupancy%29%20AS%20avg_occ%2C%20max%28parkingspacecount%29%20AS%20spaces&$where=paidparkingarea%20in%28%27Uptown%27%2C%27Uptown%20Triangle%27%29%20AND%20occupancydatetime%20between%20%272025-04-01T00%3A00%3A00%27%20and%20%272025-04-30T23%3A59%3A59%27%20AND%20date_extract_hh%28occupancydatetime%29%20between%2017%20and%2021&$group=day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea&$limit=50000)
- `parking_2025_10.csv`: [link](https://data.seattle.gov/resource/7c2e-uany.csv?$select=date_trunc_ymd%28occupancydatetime%29%20AS%20day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea%2C%20avg%28paidoccupancy%29%20AS%20avg_occ%2C%20max%28parkingspacecount%29%20AS%20spaces&$where=paidparkingarea%20in%28%27Uptown%27%2C%27Uptown%20Triangle%27%29%20AND%20occupancydatetime%20between%20%272025-10-01T00%3A00%3A00%27%20and%20%272025-10-31T23%3A59%3A59%27%20AND%20date_extract_hh%28occupancydatetime%29%20between%2017%20and%2021&$group=day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea&$limit=50000)
- `parking_2025_11.csv`: [link](https://data.seattle.gov/resource/7c2e-uany.csv?$select=date_trunc_ymd%28occupancydatetime%29%20AS%20day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea%2C%20avg%28paidoccupancy%29%20AS%20avg_occ%2C%20max%28parkingspacecount%29%20AS%20spaces&$where=paidparkingarea%20in%28%27Uptown%27%2C%27Uptown%20Triangle%27%29%20AND%20occupancydatetime%20between%20%272025-11-01T00%3A00%3A00%27%20and%20%272025-11-30T23%3A59%3A59%27%20AND%20date_extract_hh%28occupancydatetime%29%20between%2017%20and%2021&$group=day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea&$limit=50000)
- `parking_2025_12.csv`: [link](https://data.seattle.gov/resource/7c2e-uany.csv?$select=date_trunc_ymd%28occupancydatetime%29%20AS%20day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea%2C%20avg%28paidoccupancy%29%20AS%20avg_occ%2C%20max%28parkingspacecount%29%20AS%20spaces&$where=paidparkingarea%20in%28%27Uptown%27%2C%27Uptown%20Triangle%27%29%20AND%20occupancydatetime%20between%20%272025-12-01T00%3A00%3A00%27%20and%20%272025-12-31T23%3A59%3A59%27%20AND%20date_extract_hh%28occupancydatetime%29%20between%2017%20and%2021&$group=day%2C%20sourceelementkey%2C%20paidparkingarea%2C%20paidparkingsubarea&$limit=50000)

## Limitations

- Correlation only, not causal; weather, season and other factors are not controlled beyond the same-weekday comparison.
- Counts paid cars only: no garages, no unpaid or placard parking.
- `avg_occ` is a simple average over records, not time-weighted.
- Distance is straight-line, not walking distance on the street network.
- Revenue is an order-of-magnitude estimate (3-hour stays, current rate table).
- The other-events list was compiled by hand and may be incomplete.

## Author

Yejin Seo — University of Washington
