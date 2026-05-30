import streamlit as st
import requests
import pandas as pd
from pybaseball import statcast_batter
from datetime import date, timedelta
from streamlit_autorefresh import st_autorefresh

TATIS_ID = 665487
SEASON = 2026
SEASON_START = "2026-03-01"
PADRES_TEAM_ID = 135

# Team abbreviation → (park name, min HR distance in ft)
# Includes common API alternates: CWS (White Sox), TBR (Rays), KCR (Royals)
TEAM_PARK = {
    "ARI": ("Chase Field", 376),
    "ATL": ("Truist Park", 380),
    "BAL": ("Oriole Park at Camden Yards", 375),
    "BOS": ("Fenway Park", 310),
    "CHW": ("Guaranteed Rate Field", 375),
    "CWS": ("Guaranteed Rate Field", 375),
    "CIN": ("Great American Ball Park", 370),
    "CLE": ("Progressive Field", 370),
    "COL": ("Coors Field", 375),
    "DET": ("Comerica Park", 395),
    "HOU": ("Minute Maid Park", 375),
    "KC":  ("Kauffman Stadium", 410),
    "KCR": ("Kauffman Stadium", 410),
    "LAA": ("Angel Stadium", 396),
    "LAD": ("Dodger Stadium", 395),
    "MIA": ("loanDepot park", 407),
    "MIL": ("American Family Field", 400),
    "MIN": ("Target Field", 404),
    "NYM": ("Citi Field", 408),
    "NYY": ("Yankee Stadium", 399),
    "OAK": ("Oakland Coliseum", 400),
    "PHI": ("Citizens Bank Park", 401),
    "PIT": ("PNC Park", 399),
    "SD":  ("Petco Park", 396),
    "SEA": ("T-Mobile Park", 401),
    "SF":  ("Oracle Park", 399),
    "STL": ("Busch Stadium", 400),
    "TB":  ("Tropicana Field", 404),
    "TBR": ("Tropicana Field", 404),
    "TEX": ("Globe Life Field", 407),
    "TOR": ("Rogers Centre", 400),
    "WSH": ("Nationals Park", 402),
    "CHC": ("Wrigley Field", 400),
}

# Park factors (multi-year composite, runs, 100 = neutral; >105 hitter-friendly, <95 pitcher-friendly)
# Includes API alternate abbreviations
PARK_FACTORS = {
    "COL": (147, "Extreme Hitter's Park"),
    "BOS": (110, "Hitter-Friendly"),
    "CIN": (108, "Hitter-Friendly"),
    "TEX": (107, "Hitter-Friendly"),
    "CHW": (106, "Hitter-Friendly"),
    "CWS": (106, "Hitter-Friendly"),
    "ARI": (105, "Hitter-Friendly"),
    "MIL": (104, "Slight Hitter-Friendly"),
    "BAL": (103, "Slight Hitter-Friendly"),
    "LAA": (102, "Slight Hitter-Friendly"),
    "TOR": (102, "Slight Hitter-Friendly"),
    "HOU": (101, "Neutral"),
    "PHI": (101, "Neutral"),
    "ATL": (100, "Neutral"),
    "DET": (100, "Neutral"),
    "MIN": (100, "Neutral"),
    "NYY": (100, "Neutral"),
    "STL": (99,  "Neutral"),
    "WSH": (98,  "Slight Pitcher-Friendly"),
    "PIT": (98,  "Slight Pitcher-Friendly"),
    "CHC": (97,  "Slight Pitcher-Friendly"),
    "CLE": (97,  "Slight Pitcher-Friendly"),
    "KC":  (97,  "Slight Pitcher-Friendly"),
    "KCR": (97,  "Slight Pitcher-Friendly"),
    "LAD": (96,  "Pitcher-Friendly"),
    "NYM": (96,  "Pitcher-Friendly"),
    "TB":  (96,  "Pitcher-Friendly"),
    "TBR": (96,  "Pitcher-Friendly"),
    "OAK": (95,  "Pitcher-Friendly"),
    "SEA": (94,  "Pitcher-Friendly"),
    "SF":  (93,  "Pitcher-Friendly"),
    "SD":  (92,  "Pitcher-Friendly"),
    "MIA": (91,  "Pitcher-Friendly"),
}

FACTOR_EMOJI = {
    "Extreme Hitter's Park": "🔥",
    "Hitter-Friendly":       "✅",
    "Slight Hitter-Friendly":"🟡",
    "Neutral":               "⚪",
    "Slight Pitcher-Friendly":"🟠",
    "Pitcher-Friendly":      "❌",
}


@st.cache_data(ttl=300)   # 5 min — gates the YES/NO answer, needs to be fresh
def get_tatis_game_log():
    try:
        url = (
            f"https://statsapi.mlb.com/api/v1/people/{TATIS_ID}/stats"
            f"?stats=gameLog&group=hitting&season={SEASON}&gameType=R"
        )
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        return r.json().get("stats", [{}])[0].get("splits", [])
    except Exception:
        return []


@st.cache_data(ttl=1800)  # 30 min — Statcast lags several hours anyway
def get_statcast_data():
    try:
        today = date.today().strftime("%Y-%m-%d")
        df = statcast_batter(SEASON_START, today, player_id=TATIS_ID)
        return df
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=300)   # 5 min — so "next game" stays current through the day
def get_next_game():
    try:
        today = date.today().strftime("%Y-%m-%d")
        end = (date.today() + timedelta(days=14)).strftime("%Y-%m-%d")
        url = (
            f"https://statsapi.mlb.com/api/v1/schedule"
            f"?sportId=1&teamId={PADRES_TEAM_ID}&startDate={today}&endDate={end}"
            f"&gameType=R&hydrate=venue,team"
        )
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        for d in r.json().get("dates", []):
            for g in d.get("games", []):
                # Skip games that are already live or finished
                status = g.get("status", {}).get("abstractGameState", "")
                if status in ("Live", "Final"):
                    continue
                away_id = g["teams"]["away"]["team"].get("abbreviation", "")
                home_id = g["teams"]["home"]["team"].get("abbreviation", "")
                is_home = g["teams"]["home"]["team"]["id"] == PADRES_TEAM_ID
                opponent_name = (
                    g["teams"]["away"]["team"]["name"] if is_home
                    else g["teams"]["home"]["team"]["name"]
                )
                venue = g.get("venue", {}).get("name", "Unknown")
                home_abbr = home_id
                pf, pf_label = PARK_FACTORS.get(home_abbr, (100, "Neutral"))
                return {
                    "date": d["date"],
                    "opponent": opponent_name,
                    "venue": venue,
                    "home_away": "Home" if is_home else "Away",
                    "park_factor": pf,
                    "park_label": pf_label,
                    "park_emoji": FACTOR_EMOJI.get(pf_label, "⚪"),
                }
        return None
    except Exception:
        return None


def build_hr_table(splits):
    rows = []
    for g in splits:
        if int(g.get("stat", {}).get("homeRuns", 0)) > 0:
            rows.append(
                {
                    "Date": g.get("date", ""),
                    "Opponent": g.get("opponent", {}).get("name", ""),
                    "HRs in Game": g["stat"]["homeRuns"],
                    "RBIs": g["stat"]["rbi"],
                    "AB": g["stat"]["atBats"],
                }
            )
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def build_near_miss_table(sc: pd.DataFrame):
    if sc.empty:
        return pd.DataFrame(), pd.DataFrame()

    needed = {"events", "launch_angle", "launch_speed", "hit_distance_sc", "game_date", "des", "home_team"}
    if not needed.issubset(sc.columns):
        return pd.DataFrame(), pd.DataFrame()

    # Near misses: fly balls / line drives that weren't HRs, hit hard (95+ mph EV), 20–45° launch angle
    outs = sc[
        (~sc["events"].isin(["home_run"]))
        & (sc["launch_speed"] >= 95)
        & (sc["launch_angle"].between(20, 45))
        & (sc["hit_distance_sc"] >= 300)
    ].copy()

    if outs.empty:
        return pd.DataFrame(), pd.DataFrame()

    outs["game_date"] = pd.to_datetime(outs["game_date"]).dt.strftime("%Y-%m-%d")
    outs["Park"] = outs["home_team"].map(
        lambda t: TEAM_PARK.get(t.upper(), (t, 400))[0]
    )
    outs["Min HR Dist (ft)"] = outs["home_team"].map(
        lambda t: TEAM_PARK.get(t.upper(), ("", 400))[1]
    )
    outs["Would've Been HR"] = outs["hit_distance_sc"] >= outs["Min HR Dist (ft)"]

    # Round before renaming so column names are predictable
    outs["launch_speed"] = outs["launch_speed"].round(1)
    outs["launch_angle"] = outs["launch_angle"].round(0).astype("Int64")
    outs["hit_distance_sc"] = outs["hit_distance_sc"].round(0).astype("Int64")

    near = outs[
        [
            "game_date",
            "events",
            "launch_speed",
            "launch_angle",
            "hit_distance_sc",
            "Park",
            "Min HR Dist (ft)",
            "Would've Been HR",
            "des",
        ]
    ].rename(
        columns={
            "game_date": "Date",
            "events": "Result",
            "launch_speed": "Exit Velo (mph)",
            "launch_angle": "Launch Angle (°)",
            "hit_distance_sc": "Distance (ft)",
            "des": "Description",
        }
    )
    near = near.sort_values("Distance (ft)", ascending=False).reset_index(drop=True)

    # One row per hit: count how many of 30 stadiums it would've been a HR in
    all_parks = list(TEAM_PARK.values())
    seen = set()
    unique_parks = []
    for item in all_parks:
        if item not in seen:
            seen.add(item)
            unique_parks.append(item)

    friendly_rows = []
    for _, row in outs.iterrows():
        dist = int(row["hit_distance_sc"])
        hr_parks = [name for name, min_d in unique_parks if dist >= min_d]
        if hr_parks:
            friendly_rows.append(
                {
                    "Date": row["game_date"],
                    "Distance (ft)": dist,
                    "HR in n/30 Parks": f"{len(hr_parks)}/30",
                    "Stadiums": ", ".join(sorted(hr_parks)),
                    "Description": row["des"],
                }
            )
    friendly_df = pd.DataFrame(friendly_rows) if friendly_rows else pd.DataFrame()
    if not friendly_df.empty:
        friendly_df = friendly_df.sort_values("Distance (ft)", ascending=False).reset_index(drop=True)

    return near, friendly_df


# ── UI ────────────────────────────────────────────────────────────────────────

st.set_page_config(page_title="Has Fernando Tatis Jr. Hit a HR?", page_icon="⚾", layout="wide")

# Auto-refresh every 5 minutes so open tabs pick up new data after games
st_autorefresh(interval=5 * 60 * 1000, limit=None, key="poll")

st.markdown(
    """
    <style>
    .big-yes  { font-size: 12rem; font-weight: 900; color: #28a745; line-height:1; text-align:center; }
    .big-no   { font-size: 12rem; font-weight: 900; color: #dc3545; line-height:1; text-align:center; }
    .hr-count { font-size: 3rem;  font-weight: 700; color: #28a745; text-align:center; }
    .subtitle { font-size: 1.4rem; text-align:center; color: #888; margin-bottom: 2rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown("<div class='subtitle'>2026 MLB Season · Fernando Tatis Jr. · San Diego Padres</div>", unsafe_allow_html=True)

with st.spinner("Fetching stats…"):
    splits = get_tatis_game_log()
    sc_df = get_statcast_data()
    next_game = get_next_game()

total_hrs = sum(int(g.get("stat", {}).get("homeRuns", 0)) for g in splits)


def render_next_game(ng):
    if not ng:
        st.caption("No upcoming games found in the next 14 days.")
        return
    emoji = ng["park_emoji"]
    label = ng["park_label"]
    pf = ng["park_factor"]
    st.markdown(
        f"**Next game:** {ng['date']} · {ng['home_away']} vs **{ng['opponent']}**  \n"
        f"🏟️ {ng['venue']} &nbsp;·&nbsp; {emoji} {label} (park factor {pf})",
        unsafe_allow_html=True,
    )


if not splits:
    st.warning("Could not load game log from MLB Stats API. Please try again shortly.")

elif total_hrs > 0:
    st.markdown("<div class='big-yes'>YES</div>", unsafe_allow_html=True)
    st.markdown(
        f"<div class='hr-count'>⚾ {total_hrs} Home Run{'s' if total_hrs != 1 else ''} so far in 2026</div>",
        unsafe_allow_html=True,
    )
    render_next_game(next_game)
    st.divider()
    st.subheader("Home Runs by Game")
    hr_df = build_hr_table(splits)
    if not hr_df.empty:
        st.dataframe(hr_df, use_container_width=True, hide_index=True)
    else:
        st.info("Game-level HR log unavailable.")

    if not sc_df.empty and "events" in sc_df.columns:
        hr_statcast = sc_df[sc_df["events"] == "home_run"].copy()
        if not hr_statcast.empty:
            st.subheader("Statcast Details for Each HR")
            cols = [c for c in ["game_date", "launch_speed", "launch_angle", "hit_distance_sc", "des"] if c in hr_statcast.columns]
            hr_detail = hr_statcast[cols].rename(
                columns={
                    "game_date": "Date",
                    "launch_speed": "Exit Velo (mph)",
                    "launch_angle": "Launch Angle (°)",
                    "hit_distance_sc": "Distance (ft)",
                    "des": "Description",
                }
            ).sort_values("Date").reset_index(drop=True)
            st.dataframe(hr_detail, use_container_width=True, hide_index=True)

else:
    st.markdown("<div class='big-no'>NO</div>", unsafe_allow_html=True)
    st.markdown("<div class='subtitle'>No home runs yet in 2026 — but here are the closest calls.</div>", unsafe_allow_html=True)
    render_next_game(next_game)
    st.divider()

    near_df, friendly_df = build_near_miss_table(sc_df)

    if near_df.empty:
        if sc_df.empty:
            st.warning("Statcast data unavailable right now. Check back later or visit Baseball Savant directly.")
        else:
            st.info("No near-miss fly balls found yet — the season may just be getting started.")
    else:
        st.subheader("Near Misses — Hard-Hit Fly Balls (95+ mph, 300+ ft, 20–45° launch angle)")
        st.caption("Balls that left the bat with serious power but didn't leave the yard.")

        # Highlight rows that would have been HRs somewhere
        def highlight_woulda(row):
            if row.get("Would've Been HR"):
                return ["background-color: #fff3cd"] * len(row)
            return [""] * len(row)

        styled = near_df.style.apply(highlight_woulda, axis=1).format(
            {"Exit Velo (mph)": "{:.1f}"}
        )
        st.dataframe(styled, use_container_width=True, hide_index=True)

        if not friendly_df.empty:
            st.divider()
            st.subheader("🏟️ Where Those Balls Would've Been Home Runs")
            st.caption("Each ball compared against all 30 MLB stadiums.")
            st.dataframe(friendly_df, use_container_width=True, hide_index=True)
        else:
            st.info("None of the near-misses would have been HRs even in the most hitter-friendly parks.")

st.divider()
last_checked = date.today().strftime("%Y-%m-%d")
st.caption(
    f"Data: MLB Stats API (refreshes every 5 min) + Baseball Savant/Statcast (refreshes every 30 min, "
    f"typically 2–4 hrs behind live games) · Last checked: {last_checked}"
)
