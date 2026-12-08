"""
build_game_calendar.py
======================
Sub-question (yein): Kraken home games vs. nearby paid parking.
Step 1 - build a day-level game calendar for 2025.

Reads the two Hockey-Reference schedule tables (2024-25 and 2025-26) and
creates one row per day for calendar year 2025.

Output (data/processed/):
  - kraken_games_2025.csv   : Kraken games played in 2025 (home/away, attendance)
  - game_calendar_2025.csv  : 2025-01-01 to 2025-12-31, one row per day
        date, weekday, weekday_name, month, season,
        in_season, is_home_game, is_away_game, opponent, attendance,
        is_holiday, other_cpa_event, expected_event_rate,
        paid_parking_normally, exclude_reason, comparison_group

comparison_group rules (plan file §3):
  - home_game : Kraken home game day during the season
  - control   : non-game day during the season (away-game days count as control)
  - exclude   : holidays, other large Climate Pledge Arena events, off-season

How to prepare the input (pick one):
  A) On each Hockey-Reference page, use "Share & Export" > "Get table as CSV",
     and save the text as data/raw/kraken_2024_25.csv and
     data/raw/kraken_2025_26.csv
     (a saved .html copy of the page also works)
  B) Use --fetch to read directly from the URLs
     (if the site blocks the request, use option A)

Usage (run from the repo root):
  python src/build_game_calendar.py --other-events data/raw/cpa_other_events_2025.csv
  python src/build_game_calendar.py --fetch   (read the tables straight from the web)

--other-events CSV format (optional, you write it by hand):
  date,event_name
  2025-02-14,Concert X
"""

from __future__ import annotations

import argparse
import io
from pathlib import Path

import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

YEAR = 2025
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = str(ROOT / "data" / "raw")
OUT_DIR = str(ROOT / "data" / "processed")

SEASONS = {
    # season label: (default local path, Hockey-Reference URL)
    "2024-25": (f"{DATA_DIR}/kraken_2024_25.csv",
                "https://www.hockey-reference.com/teams/SEA/2025_games.html"),
    "2025-26": (f"{DATA_DIR}/kraken_2025_26.csv",
                "https://www.hockey-reference.com/teams/SEA/2026_games.html"),
}


# ---------------------------------------------------------------------------
# 1. Load
# ---------------------------------------------------------------------------
def _flat_cols(df: pd.DataFrame) -> list[str]:
    if isinstance(df.columns, pd.MultiIndex):
        return [str(c[-1]) for c in df.columns]
    return [str(c) for c in df.columns]


def _read_html_games_table(html: str) -> pd.DataFrame:
    # Hockey-Reference hides some tables inside HTML comments -> strip the markers
    html = html.replace("<!--", "").replace("-->", "")
    try:
        tables = pd.read_html(io.StringIO(html), attrs={"id": "games"})
    except ValueError:
        # fall back: search every table for one with a 'Date' column
        tables = pd.read_html(io.StringIO(html))
        tables = [t for t in tables if "Date" in _flat_cols(t)]
    if not tables:
        raise ValueError("Could not find the games table.")
    return tables[0]


def load_hr_table(source: str) -> pd.DataFrame:
    """Read a Hockey-Reference games table from a URL, .html file, or .csv file."""
    if source.startswith("http"):
        import requests  # only needed for --fetch

        resp = requests.get(
            source,
            headers={"User-Agent": "Mozilla/5.0 (student data club project)"},
            timeout=30,
        )
        resp.raise_for_status()
        df = _read_html_games_table(resp.text)
    elif Path(source).suffix.lower() in {".html", ".htm"}:
        df = _read_html_games_table(Path(source).read_text(encoding="utf-8"))
    else:
        df = pd.read_csv(source)

    df.columns = [c.strip() for c in _flat_cols(df)]
    return df


# ---------------------------------------------------------------------------
# 2. Standardize
# ---------------------------------------------------------------------------
def _find_col_by_values(df: pd.DataFrame, allowed: set[str]) -> str | None:
    """Find a column with a blank header (@, W/L, OT/SO) by its values.
    In the Hockey-Reference CSV export these columns get names like 'Unnamed: 2'."""
    for col in df.columns:
        vals = set(df[col].dropna().astype(str).str.strip()) - {"", "nan"}
        if vals and vals <= allowed:
            return col
    return None


def standardize(df: pd.DataFrame, season: str) -> pd.DataFrame:
    if "Date" not in df.columns:
        raise ValueError(f"[{season}] No 'Date' column. Columns found: {list(df.columns)}")

    # Drop header rows repeated in the middle of the table (e.g. Date == 'Date')
    df = df[df["Date"].astype(str).str.match(r"^\d{4}-\d{2}-\d{2}$")].copy()

    ha_col = _find_col_by_values(df, {"@"})
    if ha_col is None:
        raise ValueError(f"[{season}] Could not find the home/away ('@') column. "
                         f"Columns found: {list(df.columns)}")
    res_col = _find_col_by_values(df, {"W", "L"})
    ot_col = _find_col_by_values(df, {"OT", "SO"})

    out = pd.DataFrame({
        "date": pd.to_datetime(df["Date"]).dt.normalize(),
        "season": season,
        "is_home": df[ha_col].fillna("").astype(str).str.strip() != "@",
        "opponent": df["Opponent"].astype(str).str.strip() if "Opponent" in df else pd.NA,
    })
    if "Att." in df.columns:
        out["attendance"] = pd.to_numeric(
            df["Att."].astype(str).str.replace(",", "", regex=False), errors="coerce"
        )
    else:
        out["attendance"] = pd.NA
    out["result"] = df[res_col].values if res_col else pd.NA
    out["ot"] = df[ot_col].values if ot_col else pd.NA
    if "Time" in df.columns:  # keep the start time if the table has it
        out["start_time"] = df["Time"].values
    return out.reset_index(drop=True)


# ---------------------------------------------------------------------------
# 3. Build calendar
# ---------------------------------------------------------------------------
def build_calendar(games: pd.DataFrame, other_events: pd.DataFrame | None) -> pd.DataFrame:
    cal = pd.DataFrame({"date": pd.date_range(f"{YEAR}-01-01", f"{YEAR}-12-31", freq="D")})
    cal["weekday"] = cal["date"].dt.weekday            # 0=Mon ... 6=Sun
    cal["weekday_name"] = cal["date"].dt.day_name()
    cal["month"] = cal["date"].dt.month

    # Season window: first game to last game of each season (away games included)
    cal["season"] = pd.NA
    for season, g in games.groupby("season"):
        start, end = g["date"].min(), g["date"].max()
        cal.loc[cal["date"].between(start, end), "season"] = season
    cal["in_season"] = cal["season"].notna()

    home = games[games["is_home"]].drop_duplicates("date")
    away = games[~games["is_home"]].drop_duplicates("date")
    cal["is_home_game"] = cal["date"].isin(home["date"])
    cal["is_away_game"] = cal["date"].isin(away["date"])
    cal = cal.merge(home[["date", "opponent", "attendance"]], on="date", how="left")

    holidays = USFederalHolidayCalendar().holidays(f"{YEAR}-01-01", f"{YEAR}-12-31")
    cal["is_holiday"] = cal["date"].isin(holidays)

    if other_events is not None and len(other_events):
        ev_dates = pd.to_datetime(other_events["date"]).dt.normalize()
        cal["other_cpa_event"] = cal["date"].isin(ev_dates)
    else:
        cal["other_cpa_event"] = False

    # SDOT: on days with 10,000+ attendee events, Uptown gets event rates
    # and paid hours extend from 8 PM to 10 PM
    cal["expected_event_rate"] = cal["is_home_game"] | cal["other_cpa_event"]
    # Paid parking normally runs Mon-Sat; Sundays may be paid only on event days
    cal["paid_parking_normally"] = cal["weekday"] != 6

    # Exclusion reasons (joined with ';' if more than one)
    reasons = pd.Series("", index=cal.index)
    reasons = reasons.where(cal["in_season"], reasons + "off_season;")
    reasons = reasons.where(~cal["is_holiday"], reasons + "holiday;")
    reasons = reasons.where(~(cal["other_cpa_event"] & ~cal["is_home_game"]),
                            reasons + "other_cpa_event;")
    cal["exclude_reason"] = reasons.str.rstrip(";")

    cal["comparison_group"] = "control"
    cal.loc[cal["is_home_game"], "comparison_group"] = "home_game"
    cal.loc[cal["exclude_reason"] != "", "comparison_group"] = "exclude"
    return cal


# ---------------------------------------------------------------------------
# 4. Summary
# ---------------------------------------------------------------------------
def print_summary(games_2025: pd.DataFrame, cal: pd.DataFrame) -> None:
    order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    print("\n=== Kraken games in 2025 ===")
    print(games_2025.groupby(["season", "is_home"]).size()
          .rename(index={True: "home", False: "away"}, level=1).to_string())

    print("\n=== Days per comparison group (by weekday) ===")
    tab = (pd.crosstab(cal["weekday_name"], cal["comparison_group"])
           .reindex(order).fillna(0).astype(int))
    print(tab.to_string())

    dropped = cal[cal["is_home_game"] & (cal["comparison_group"] == "exclude")]
    if len(dropped):
        print("\n[Note] Home games dropped from the comparison:")
        print(dropped[["date", "weekday_name", "opponent", "exclude_reason"]]
              .to_string(index=False))

    sun_home = int((cal["is_home_game"] & (cal["weekday"] == 6)).sum())
    if sun_home:
        print(f"\n[Note] {sun_home} Sunday home games: street parking is normally free "
              "on Sundays, so same-weekday control days may have no parking data.")

    att = games_2025.loc[games_2025["is_home"], "attendance"].dropna()
    if len(att):
        print(f"\nHome attendance: min {att.min():,.0f} / median {att.median():,.0f} / "
              f"max {att.max():,.0f}  (if the spread is small, an attendance "
              "scatter plot won't say much)")


# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description="Build the 2025 Kraken game-day calendar.")
    ap.add_argument("--season-2425", default=SEASONS["2024-25"][0],
                    help="2024-25 table (.csv/.html)")
    ap.add_argument("--season-2526", default=SEASONS["2025-26"][0],
                    help="2025-26 table (.csv/.html)")
    ap.add_argument("--fetch", action="store_true",
                    help="read directly from the Hockey-Reference URLs")
    ap.add_argument("--other-events", default=None,
                    help="(optional) other CPA events CSV with columns: date,event_name")
    ap.add_argument("--outdir", default=OUT_DIR)
    args = ap.parse_args()

    sources = {
        "2024-25": SEASONS["2024-25"][1] if args.fetch else args.season_2425,
        "2025-26": SEASONS["2025-26"][1] if args.fetch else args.season_2526,
    }

    frames = []
    for season, src in sources.items():
        print(f"Loading {season} from {src}")
        frames.append(standardize(load_hr_table(src), season))
    games = pd.concat(frames, ignore_index=True)

    other = pd.read_csv(args.other_events) if args.other_events else None
    cal = build_calendar(games, other)
    games_2025 = games[games["date"].dt.year == YEAR].sort_values("date")

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    games_2025.to_csv(outdir / "kraken_games_2025.csv", index=False)
    cal.to_csv(outdir / "game_calendar_2025.csv", index=False)

    print_summary(games_2025, cal)
    print(f"\nSaved: {outdir / 'kraken_games_2025.csv'}")
    print(f"Saved: {outdir / 'game_calendar_2025.csv'}")


if __name__ == "__main__":
    main()
