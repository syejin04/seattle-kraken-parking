"""
Kraken Home Games & Uptown Paid Parking (Seattle Sports Economy - NHL Case Study)
================================================================================
Yejin Seo - Relationship between Kraken home games and surrounding paid parking
demand & revenue (by distance from Climate Pledge Arena)

Inputs (run src/merge_monthly.py and src/build_game_calendar.py first)
------
data/raw/parking_uptown_2025.csv        SDOT 2025 Paid Parking Occupancy, aggregated per day x
                                        block face, 5-10 PM (day, sourceelementkey,
                                        paidparkingarea, paidparkingsubarea, avg_occ, spaces)
data/raw/blockface_locations.csv        sourceelementkey -> location "POINT (lon lat)"
data/raw/uptown_blockface_rates.csv     Uptown rows of the SDOT Blockface Inventory (normal rates)
data/processed/game_calendar_2025.csv   output of build_game_calendar.py (with --other-events)

Outputs (output/)
-----------------
fig1_gameday_vs_nongame.png     Finding 1: game nights vs. non-game nights
fig2_by_weekday.png             Finding 2: the same comparison by day of week (dumbbell)
fig4_map_bonus.png              Bonus: map of block faces coloured by game-night lift
fig3_lift_by_distance.png       Finding 3: occupancy lift by distance from the arena
summary.txt / summary.json      numbers for the slides
table_*.csv                     cleaned tables

Run (from the repo root):  pip install -r requirements.txt  ->  python src/kraken_parking_analysis.py
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW, PROCESSED, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed", ROOT / "output"

# Study rules -----------------------------------------------------------------
# Uptown is paid 5-10 PM Mon-Sat on normal days ($2/h) and on event days (event rates),
# so both kinds of night are comparable. Uptown Triangle's normal paid hours end at 6 PM,
# so it is left out of the comparison.
AREA = "Uptown"
WINDOW_HOURS = 5                      # 5:00-9:59 PM
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]  # Sundays: no data

ARENA_LAT, ARENA_LON = 47.6221, -122.3540
BANDS = [0, 200, 400, 600, 5_000]
BAND_LABELS = ["0-200 m", "200-400 m", "400-600 m", "600 m+"]

# SDOT event rates in Uptown: $4/h first 2 h, then $10/h. A typical 3-hour game-night stay
# pays 4 + 4 + 10 = $18 -> $6/h. Normal evening rate comes from the inventory ($2/h).
EVENT_RATE_PER_HOUR = (4 + 4 + 10) / 3

NAVY, BLUE, GOLD, GREY = "#0d2b55", "#3b7dbf", "#e0a526", "#8a8a8a"


# 1. Load ---------------------------------------------------------------------
def load():
    park = pd.read_csv(RAW / "parking_uptown_2025.csv")
    park["day"] = pd.to_datetime(park["day"])
    park = park[(park["paidparkingarea"] == AREA) & (park["spaces"] > 0)].copy()
    park["sourceelementkey"] = park["sourceelementkey"].astype(str)

    cal = pd.read_csv(PROCESSED / "game_calendar_2025.csv", parse_dates=["date"])
    cal = cal.rename(columns={"date": "day"})
    park = park.merge(cal[["day", "weekday_name", "comparison_group", "opponent"]], on="day", how="left")
    park = park[park["comparison_group"].isin(["home_game", "control"])
                & park["weekday_name"].isin(WEEKDAYS)]
    park["occ_rate"] = park["avg_occ"] / park["spaces"]

    loc = pd.read_csv(RAW / "blockface_locations.csv").drop_duplicates("sourceelementkey")
    loc["sourceelementkey"] = loc["sourceelementkey"].astype(str)
    xy = loc["location"].str.findall(r"-?\d+\.\d+")
    loc["lon"] = xy.str[0].astype(float)
    loc["lat"] = xy.str[1].astype(float)
    loc["dist_m"] = [haversine(ARENA_LAT, ARENA_LON, a, b) for a, b in zip(loc["lat"], loc["lon"])]

    inv = pd.read_csv(RAW / "uptown_blockface_rates.csv", low_memory=False)
    inv = inv[inv["PAIDAREA"] == AREA][["ELMNTKEY", "PAID_SPACES"] +
                                       [f"{d}_{k}{i}" for d in ("WKD", "SAT")
                                        for k in ("RATE", "START", "END") for i in (1, 2, 3)]]
    inv["sourceelementkey"] = inv["ELMNTKEY"].astype(str)
    return park, cal, loc, inv


def haversine(lat1, lon1, lat2, lon2):
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2 +
         math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(a))


def normal_evening_rate(inv: pd.DataFrame, prefix: str) -> pd.Series:
    """Average normal $/h over 5-10 PM per blockface, from the inventory rate slots."""
    hours = range(17 * 60, 22 * 60, 60)
    out = []
    for _, row in inv.iterrows():
        vals = []
        for m in hours:
            rate = 0.0
            for i in (1, 2, 3):
                s, e, r = row[f"{prefix}_START{i}"], row[f"{prefix}_END{i}"], row[f"{prefix}_RATE{i}"]
                if pd.notna(s) and pd.notna(e) and s <= m <= e:
                    rate = float(r)
            vals.append(rate)
        out.append(np.mean(vals))
    return pd.Series(out, index=inv["sourceelementkey"])


# 2. Day-level table ----------------------------------------------------------
def daily(park: pd.DataFrame) -> pd.DataFrame:
    d = (park.groupby(["day", "weekday_name", "comparison_group", "opponent"], dropna=False)
             .agg(cars=("avg_occ", "sum"), spaces=("spaces", "sum"),
                  blockfaces=("sourceelementkey", "nunique"))
             .reset_index())
    d["occ_pct"] = d["cars"] / d["spaces"] * 100
    return d.sort_values("day")


# Chart style ------------------------------------------------------------------
# Validated pair (dataviz validator, light): blue = non-game night, orange = Kraken game.
C_CTRL, C_GAME = "#257de0", "#f47230"
INK, INK2, GRID, SURF = "#191919", "#666666", "#e6e6e6", "#ffffff"
C_NEG = "#ec4647"

plt.rcParams.update({
    "font.family": ["DM Sans", "DejaVu Sans"], "font.size": 12,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "axes.titlesize": 16,
    "axes.titleweight": "bold", "axes.titlecolor": INK, "axes.titlelocation": "left",
    "axes.titlepad": 28, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 1, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "xtick.major.size": 0, "ytick.major.size": 0, "savefig.facecolor": SURF,
    "figure.facecolor": SURF, "legend.frameon": False,
})


def subtitle(ax, text):
    ax.text(0, 1.02, text, transform=ax.transAxes, fontsize=12, color=INK2, va="bottom")


def source(fig, text="Source: SDOT 2025 Paid Parking Occupancy; Hockey-Reference. Uptown, Mon-Sat, 5-10 PM."):
    fig.text(0.01, 0.01, text, fontsize=9, color=INK2)


def save(fig, name):
    fig.savefig(OUT / name, dpi=250)
    plt.close(fig)


# 3. Findings -----------------------------------------------------------------
def finding1(d: pd.DataFrame) -> dict:
    from scipy import stats
    g = d[d["comparison_group"] == "home_game"]["occ_pct"]
    c = d[d["comparison_group"] == "control"]["occ_pct"]
    base = d[d["comparison_group"] == "control"].groupby("weekday_name")["occ_pct"].mean()
    games = d[d["comparison_group"] == "home_game"].copy()
    games["lift_same_wd"] = games["occ_pct"] - games["weekday_name"].map(base)
    # Correlation between "is a game night" (0/1) and occupancy = point-biserial r
    is_game = (d["comparison_group"] == "home_game").astype(int)
    r_pb, p_pb = stats.pointbiserialr(is_game, d["occ_pct"])
    t_p = stats.ttest_ind(g, c, equal_var=False).pvalue

    rng = np.random.default_rng(7)
    fig, ax = plt.subplots(figsize=(9, 6))
    for x, vals, col, lab in [(0, c, C_CTRL, "Non-game nights"), (1, g, C_GAME, "Kraken home games")]:
        jit = rng.uniform(-0.17, 0.17, len(vals))
        ax.scatter(x + jit, vals, s=46, color=col, alpha=0.75, edgecolor=SURF, linewidth=1.2, zorder=3)
        m = vals.mean()
        ax.plot([x - 0.3, x + 0.3], [m, m], color=INK, lw=2.5, zorder=4, solid_capstyle="round")
        ax.text(x + 0.34, m, f"{m:.1f}%", va="center", fontsize=15, fontweight="bold", color=INK)
    ax.annotate("", xy=(0.82, g.mean()), xytext=(0.82, c.mean()),
                arrowprops=dict(arrowstyle="->", color=INK2, lw=1.4))
    ax.text(0.78, (g.mean() + c.mean()) / 2, f"+{g.mean() - c.mean():.1f} pp\n({g.mean() / c.mean():.1f}x)",
            ha="right", va="center", fontsize=12, color=INK)
    ax.set_xticks([0, 1], [f"Non-game nights\n(n={len(c)})", f"Kraken home games\n(n={len(g)})"])
    ax.set_xlim(-0.55, 1.75)
    ax.set_ylim(0, max(g.max(), c.max()) + 8)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.grid(axis="x", visible=False)
    ax.set_title("Game nights fill Uptown street parking")
    subtitle(ax, f"Each dot is one night: average paid occupancy, 5-10 PM. Bar = mean. "
                 f"Point-biserial r = {r_pb:.2f}")
    source(fig)
    fig.subplots_adjust(left=0.08, right=0.97, top=0.85, bottom=0.14)
    save(fig, "fig1_gameday_vs_nongame.png")
    games.to_csv(OUT / "table_game_nights.csv", index=False)
    return {"occ_game_pct": g.mean(), "occ_control_pct": c.mean(),
            "lift_pp": g.mean() - c.mean(), "ratio": g.mean() / c.mean(),
            "same_weekday_lift_pp": games["lift_same_wd"].mean(),
            "games_above_weekday_avg": int((games["lift_same_wd"] > 0).sum()),
            "n_game_nights": len(g), "n_control_nights": len(c),
            "r_game_vs_occupancy": r_pb, "p_value_ttest": t_p,
            "min_game_pct": g.min(), "max_control_pct": c.max()}


def finding2(d: pd.DataFrame) -> dict:
    t = (d.groupby(["weekday_name", "comparison_group"])["occ_pct"].agg(["mean", "count"])
          .unstack("comparison_group").reindex(WEEKDAYS))
    ctrl, game, n = t[("mean", "control")], t[("mean", "home_game")], t[("count", "home_game")]
    lift = game - ctrl
    y = np.arange(len(WEEKDAYS))[::-1]

    fig, ax = plt.subplots(figsize=(9, 6))
    for yi, cv, gv, lv, ni, wd in zip(y, ctrl, game, lift, n, WEEKDAYS):
        ax.plot([cv, gv], [yi, yi], color="#c9c9c9", lw=3, solid_capstyle="round", zorder=2)
        ax.scatter(cv, yi, s=110, color=C_CTRL, edgecolor=SURF, linewidth=2, zorder=3)
        ax.scatter(gv, yi, s=110, color=C_GAME, edgecolor=SURF, linewidth=2, zorder=3)
        games_txt = f"{int(ni)} game" + ("" if ni == 1 else "s")
        ax.text(62, yi, f"+{lv:.0f} pp", va="center", fontsize=14, fontweight="bold", color=INK)
        ax.text(70, yi, games_txt, va="center", fontsize=10, color=INK2)
    ax.set_yticks(y, WEEKDAYS)
    ax.tick_params(axis="y", labelsize=13, labelcolor=INK)
    ax.set_xlim(10, 76)
    ax.set_xticks(range(10, 61, 10))
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Average paid occupancy, 5-10 PM")
    ax.scatter([], [], s=90, color=C_CTRL, label="Non-game night")
    ax.scatter([], [], s=90, color=C_GAME, label="Kraken home game")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, fontsize=11, handletextpad=0.3)
    ax.text(62, y[0] + 0.75, "Lift", fontsize=11, color=INK2)
    ax.set_title("Weeknight games add the most; Saturdays are busy anyway", pad=44)
    source(fig)
    fig.subplots_adjust(left=0.14, right=0.97, top=0.82, bottom=0.14)
    save(fig, "fig2_by_weekday.png")

    t.columns = [f"{a}_{b}" for a, b in t.columns]
    t["lift_pp"] = lift
    t.to_csv(OUT / "table_by_weekday.csv")
    out = {f"lift_{wd[:3]}_pp": float(v) for wd, v in lift.items() if pd.notna(v)}
    out["weekday_min_lift"] = f"{lift.idxmin()} {lift.min():+.1f} pp"
    out["weekday_max_lift"] = f"{lift.idxmax()} {lift.max():+.1f} pp"
    return out


def finding3(park: pd.DataFrame, loc: pd.DataFrame) -> dict:
    from scipy import stats
    bf = (park.groupby(["sourceelementkey", "comparison_group"])["occ_rate"].mean()
              .unstack().dropna())
    bf["lift_pp"] = (bf["home_game"] - bf["control"]) * 100
    bf["game_pct"] = bf["home_game"] * 100
    bf = bf.reset_index().merge(loc[["sourceelementkey", "blockfacename", "dist_m", "lat", "lon"]],
                                on="sourceelementkey")
    bf["band"] = pd.cut(bf["dist_m"], BANDS, labels=BAND_LABELS, right=False)
    bands = bf.groupby("band", observed=False)["lift_pp"].agg(["mean", "count"])
    r, p = stats.pearsonr(bf["dist_m"], bf["lift_pp"])
    beyond = bf[bf["dist_m"] >= 200]
    r2, p2 = stats.pearsonr(beyond["dist_m"], beyond["lift_pp"])
    closed = bf[(bf["dist_m"] < 200) & (bf["game_pct"] < 2) & (bf["control"] * 100 > 5)]

    # --- scatter: every block, band means as steps
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.axvspan(0, 200, color="#f3f3f3", zorder=0)
    ax.axhline(0, color="#b5b5b5", lw=1, zorder=1)
    other = bf.drop(closed.index)
    ax.scatter(other["dist_m"], other["lift_pp"], s=44, color=C_GAME, alpha=0.7,
               edgecolor=SURF, linewidth=1.2, zorder=3)
    ax.scatter(closed["dist_m"], closed["lift_pp"], s=60, color=C_NEG, edgecolor=SURF,
               linewidth=1.5, zorder=4)
    for (lo, hi), (lab, row) in zip(zip(BANDS[:-1], [200, 400, 600, bf["dist_m"].max() + 20]),
                                    bands.iterrows()):
        ax.plot([lo + 8, hi - 8], [row["mean"]] * 2, color=INK, lw=2.5, zorder=5, solid_capstyle="round")
        ax.text((lo + hi) / 2, row["mean"] + 3.5, f"{row['mean']:+.0f} pp", ha="center",
                fontsize=13, fontweight="bold", color=INK, zorder=6,
                bbox=dict(boxstyle="round,pad=0.15", fc=SURF, ec="none", alpha=0.85))
    ax.annotate("Curbs beside the arena go\nnearly empty on game nights\n(likely event restrictions)",
                xy=(closed["dist_m"].mean(), closed["lift_pp"].mean()), xytext=(12, 62),
                fontsize=10.5, color=INK, va="center",
                bbox=dict(boxstyle="round,pad=0.3", fc=SURF, ec=GRID),
                arrowprops=dict(arrowstyle="->", color=INK2, lw=1.2))
    ax.set_xlim(0, bf["dist_m"].max() + 30)
    ax.set_ylim(min(-22, bf["lift_pp"].min() - 4), bf["lift_pp"].max() + 6)
    ax.set_xlabel("Straight-line distance from Climate Pledge Arena (m)")
    ax.set_ylabel("Game-night lift (percentage points)")
    ax.set_title("Fans park one to three blocks away, not at the door")
    subtitle(ax, f"Each dot is one block face. Black bars = average per 200 m band. "
                 f"Distance vs. lift r = {r:.2f}; beyond 200 m r = {r2:.2f}")
    source(fig)
    fig.subplots_adjust(left=0.09, right=0.97, top=0.85, bottom=0.14)
    save(fig, "fig3_lift_by_distance.png")

    # --- bonus map: blocks coloured by lift (diverging, grey midpoint)
    from matplotlib.colors import TwoSlopeNorm, LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("div", ["#ec4647", "#efefef", "#257de0"])
    lim = 40.0   # clip the scale so typical blocks are readable; extremes saturate
    fig, ax = plt.subplots(figsize=(8, 8))
    sc = ax.scatter(bf["lon"], bf["lat"], c=bf["lift_pp"], cmap=cmap,
                    norm=TwoSlopeNorm(0, -lim, lim), s=80, edgecolor="#8a8a8a", linewidth=0.6, zorder=3)
    ax.scatter(ARENA_LON, ARENA_LAT, marker="*", s=420, color=INK, zorder=4)
    ax.text(ARENA_LON, ARENA_LAT + 0.00045, "Climate Pledge Arena", ha="center", va="bottom",
            fontsize=11, fontweight="bold", color=INK, zorder=5,
            bbox=dict(boxstyle="round,pad=0.25", fc=SURF, ec=GRID))
    for rad in (200, 400, 600):
        dlat = rad / 111_320
        dlon = rad / (111_320 * math.cos(math.radians(ARENA_LAT)))
        th = np.linspace(0, 2 * np.pi, 200)
        ax.plot(ARENA_LON + dlon * np.cos(th), ARENA_LAT + dlat * np.sin(th),
                color="#b5b5b5", lw=1, ls="-", zorder=1)
        ax.text(ARENA_LON + dlon * 0.71, ARENA_LAT + dlat * 0.71, f"{rad} m", fontsize=9, color=INK2)
    ax.set_aspect(1 / math.cos(math.radians(ARENA_LAT)))
    ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
    for s_ in ax.spines.values():
        s_.set_visible(False)
    cb = fig.colorbar(sc, ax=ax, shrink=0.6, pad=0.02, extend="both")
    cb.set_label("Game-night lift (pp)", color=INK2)
    cb.outline.set_visible(False)
    ax.set_title("Where game-night parking demand lands")
    subtitle(ax, "Each dot is one Uptown block face. Blue = fuller on game nights, red = emptier.")
    ax.text(0, -0.03, "Source: SDOT 2025 Paid Parking Occupancy; Hockey-Reference. Uptown, Mon-Sat, 5-10 PM.", transform=ax.transAxes, fontsize=9, color=INK2, va="top")
    fig.savefig(OUT / "fig4_map_bonus.png", dpi=250, bbox_inches="tight", pad_inches=0.3)
    plt.close(fig)

    bf.sort_values("dist_m").to_csv(OUT / "table_blockface_lift.csv", index=False)
    out = {f"lift_{lab}": float(v) for lab, v in bands["mean"].items()}
    out.update({"r_distance_vs_lift": r, "p_distance_vs_lift": p,
                "r_distance_vs_lift_beyond_200m": r2, "p_beyond_200m": p2,
                "n_blocks_near_arena_closed": len(closed),
                "n_blockfaces": len(bf), "max_dist_m": float(bf["dist_m"].max())})
    return out


def revenue(park: pd.DataFrame, inv: pd.DataFrame) -> dict:
    """Rough: paid cars x 5 h x $/h. Game nights at event rates, other nights at normal rates."""
    wkd = normal_evening_rate(inv, "WKD")
    sat = normal_evening_rate(inv, "SAT")
    p = park.copy()
    p["normal_rate"] = np.where(p["weekday_name"] == "Saturday",
                                p["sourceelementkey"].map(sat), p["sourceelementkey"].map(wkd))
    p["rate"] = np.where(p["comparison_group"] == "home_game", EVENT_RATE_PER_HOUR, p["normal_rate"])
    p["rev"] = p["avg_occ"] * WINDOW_HOURS * p["rate"]
    per_day = p.groupby(["day", "weekday_name", "comparison_group"])["rev"].sum().reset_index()
    base = per_day[per_day["comparison_group"] == "control"].groupby("weekday_name")["rev"].mean()
    g = per_day[per_day["comparison_group"] == "home_game"].copy()
    g["extra"] = g["rev"] - g["weekday_name"].map(base)
    return {"normal_rate_per_hour": float(np.nanmean(wkd)),
            "event_rate_per_hour": EVENT_RATE_PER_HOUR,
            "rev_game_night": g["rev"].mean(),
            "rev_normal_night": per_day.loc[per_day["comparison_group"] == "control", "rev"].mean(),
            "rev_extra_per_game": g["extra"].mean(),
            "rev_extra_total_2025": g["extra"].sum(),
            "n_games_revenue": len(g)}


# Main ------------------------------------------------------------------------
def main():
    OUT.mkdir(exist_ok=True)
    park, cal, loc, inv = load()
    d = daily(park)
    d.to_csv(OUT / "table_daily_occupancy.csv", index=False)

    res = {"area": AREA, "window": "5-10 PM, Mon-Sat",
           "blockfaces_in_data": int(park["sourceelementkey"].nunique())}
    res.update(finding1(d))
    res.update(finding2(d))
    res.update(finding3(park, loc))
    res.update(revenue(park, inv))

    clean = {k: (float(f"{v:.3g}") if k.startswith("p_") else round(float(v), 2))
             if isinstance(v, (float, np.floating)) else v for k, v in res.items()}
    (OUT / "summary.json").write_text(json.dumps(clean, indent=2))
    lines = ["KRAKEN x UPTOWN PARKING - SUMMARY", "=" * 40] + [f"{k:28s} {v}" for k, v in clean.items()]
    lines += ["", "Revenue is a rough estimate: paid cars x 5 h x rate.",
              f"Game nights at event rates (~${EVENT_RATE_PER_HOUR:.2f}/h for a 3-hour stay), "
              "other nights at the inventory's normal evening rate.",
              "Correlation only, not causal. Sundays and holidays excluded (free parking, no data).",
              "Uptown Triangle excluded: its normal paid hours end at 6 PM."]
    (OUT / "summary.txt").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
