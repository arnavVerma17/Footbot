"""One pre-match feature contract for historical training and future inference."""
from collections import defaultdict, deque
import math
import pandas as pd
from src.settings import CONFIG
from src.features.elo import expected_score
from src.features.poisson import calculate_poisson_probabilities

FORM = CONFIG["features"]["rolling_window"]
H2H = CONFIG["features"]["h2h_window"]
POISSON = CONFIG["features"]["poisson_window"]
INITIAL = CONFIG["elo"]["initial_rating"]
K = CONFIG["elo"]["k_factor"]
ADVANTAGE = CONFIG["elo"]["home_advantage"]
STATS = ("shots","shots_on_target","corners","fouls","yellow","red")
TEAM_KEYS = ("elo","form_points","form_wins","form_draws","form_losses","form_goals_for","form_goals_against","history_matches","win_rate","draw_rate","venue_win_rate","venue_history_matches","avg_goal_difference","rest_days")
FEATURE_NAMES = tuple([f"{side}_{key}" for side in ("home","away") for key in TEAM_KEYS + tuple(f"avg_{s}" for s in STATS) + ("avg_shots_against","avg_shots_on_target_against")] + ["elo_difference","form_points_difference","goal_difference_strength","h2h_matches_count","h2h_home_win_rate","h2h_away_win_rate","h2h_draw_rate","h2h_home_avg_goals","h2h_away_avg_goals","expected_home_xg","expected_away_xg","poisson_home_prob","poisson_draw_prob","poisson_away_prob"])

def mean(values, default=0.0):
    vals = [float(v) for v in values if v is not None and pd.notna(v)]
    return sum(vals) / len(vals) if vals else default

class FeatureState:
    def __init__(self):
        self.ratings = {}
        self.history = defaultdict(lambda: deque(maxlen=max(FORM, POISSON)))
        self.venue = defaultdict(lambda: deque(maxlen=FORM))
        self.h2h = defaultdict(lambda: deque(maxlen=H2H))
        self.last_date = None

    def team_features(self, key, venue, date):
        hist = list(self.history.get(key, []))[-FORM:]
        vhist = list(self.venue.get((*key, venue), []))
        n = len(hist)
        wins = sum(m["points"] == 3 for m in hist)
        draws = sum(m["points"] == 1 for m in hist)
        result = {
            "elo": self.ratings.get(key, INITIAL), "form_points": sum(m["points"] for m in hist),
            "form_wins": wins, "form_draws": draws, "form_losses": n-wins-draws,
            "form_goals_for": sum(m["gf"] for m in hist), "form_goals_against": sum(m["ga"] for m in hist),
            "history_matches": n, "win_rate": wins/n if n else 0.0, "draw_rate": draws/n if n else 0.0,
            "venue_win_rate": mean([m["points"] == 3 for m in vhist]), "venue_history_matches": len(vhist),
            "avg_goal_difference": mean([m["gf"]-m["ga"] for m in hist]),
            "rest_days": min(90, (date-hist[-1]["date"]).days) if hist else float("nan"),
        }
        for stat in (*STATS,"shots_against","shots_on_target_against"):
            result[f"avg_{stat}"] = mean([m.get(stat) for m in hist], float("nan"))
        return result

    def snapshot(self, league, home, away, date):
        date = pd.Timestamp(date).normalize()
        hk, ak = (league,home), (league,away)
        h, a = self.team_features(hk,"home",date), self.team_features(ak,"away",date)
        row = {f"{side}_{k}":v for side,values in (("home",h),("away",a)) for k,v in values.items()}
        row.update(elo_difference=h["elo"]-a["elo"], form_points_difference=h["form_points"]-a["form_points"], goal_difference_strength=h["avg_goal_difference"]-a["avg_goal_difference"])
        meetings = self.h2h.get((league,*sorted((home,away))), [])
        scores = [(m["home_goals"],m["away_goals"]) if m["home_team"] == home else (m["away_goals"],m["home_goals"]) for m in meetings]
        row.update(h2h_matches_count=len(scores), h2h_home_win_rate=mean([x>y for x,y in scores]), h2h_away_win_rate=mean([x<y for x,y in scores]), h2h_draw_rate=mean([x==y for x,y in scores]), h2h_home_avg_goals=mean([x for x,y in scores]), h2h_away_avg_goals=mean([y for x,y in scores]))
        hh, ah = list(self.history.get(hk,[]))[-POISSON:], list(self.history.get(ak,[]))[-POISSON:]
        xg_h = max(.2,(mean([m["gf"] for m in hh],1.4)+mean([m["ga"] for m in ah],1.4))/2*1.1)
        xg_a = max(.2,(mean([m["gf"] for m in ah],1.3)+mean([m["ga"] for m in hh],1.3))/2*.9)
        probabilities = calculate_poisson_probabilities(xg_h,xg_a)
        row.update(expected_home_xg=xg_h, expected_away_xg=xg_a, **{k:probabilities[k] for k in ("poisson_home_prob","poisson_draw_prob","poisson_away_prob")})
        return {k:row[k] for k in FEATURE_NAMES}

    def update(self, match):
        league, home, away = match["league"],match["home_team"],match["away_team"]
        hk, ak = (league,home),(league,away)
        eh, ea = self.ratings.get(hk,INITIAL),self.ratings.get(ak,INITIAL)
        score = {"H":1,"D":.5,"A":0}[match["result"]]
        delta = K*(score-expected_score(eh+ADVANTAGE,ea))
        self.ratings[hk], self.ratings[ak] = eh+delta, ea-delta
        date = pd.Timestamp(match["date"]).normalize()
        for side,other,key in (("home","away",hk),("away","home",ak)):
            gf,ga = match[f"{side}_goals"],match[f"{other}_goals"]
            record = {"gf":gf,"ga":ga,"date":date,"points":3 if gf>ga else (1 if gf==ga else 0)}
            record.update({stat:match.get(f"{side}_{stat}") for stat in STATS})
            record.update({f"{stat}_against":match.get(f"{other}_{stat}") for stat in ("shots","shots_on_target")})
            self.history[key].append(record)
            self.venue[(*key,side)].append(record)
        self.h2h[(league,*sorted((home,away)))].append(match)
        self.last_date = date

def replay(matches, build_features=True, state_class=FeatureState):
    state = state_class()
    df = matches.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    df = df.sort_values(["date","league","home_team","away_team"])
    rows = []
    # Same-day matches never influence each other, regardless of missing kickoff times.
    for _, group in df.groupby("date", sort=True):
        records = group.to_dict("records")
        if build_features:
            for m in records:
                rows.append({**{k:m[k] for k in ("date","league","home_team","away_team","result")}, **state.snapshot(m["league"],m["home_team"],m["away_team"],m["date"])})
        for m in records:
            state.update(m)
    return pd.DataFrame(rows), state
