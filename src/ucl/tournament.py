"""Custom UCL knockout scenarios; regulation model + empirical scorelines + Monte Carlo."""
from collections import Counter
import math
import numpy as np

from src.ucl.model import resources, predict_candidate

SIZES = (4, 8, 16)
STAGES = {16: "Round of 16", 8: "Quarter-finals", 4: "Semi-finals", 2: "Final"}
SEED_ORDER = {4: (1,4,2,3), 8: (1,8,4,5,2,7,3,6),
              16: (1,16,8,9,4,13,5,12,2,15,7,10,3,14,6,11)}


def options():
    rows, _, codes, _, report, state = resources()
    latest = rows[-1]["season"]
    current = {m[k] for m in rows if m["season"] == latest for k in ("home", "away")}
    ranked = sorted(current, key=lambda c: (-state.elo[c], c))
    clubs = [{"name":name,"elo":round(state.elo[name],1),"last_seen":state.last_seen[name],
              "latest_season":name in current,"country":codes[name]}
             for name in sorted(codes,key=lambda n:(n not in current,n.casefold()))]
    defaults = {str(size):[ranked[i-1] for i in SEED_ORDER[size]] for size in SIZES}
    return {"clubs":clubs,"defaults":defaults,"latest_season":latest,"data_as_of":rows[-1]["date"],
            "model":report["recommended_label"],"min_trials":1000,"max_trials":20000,"default_trials":10000}


def score_distributions(rows, report, model, state, clubs):
    """P(score)=P(90-minute outcome|clubs)*P(score|outcome, training data).

    Neutral fixtures average both team orientations to remove arbitrary home designation.
    Only training-period results estimate conditional score frequencies.
    """
    counts = Counter((m["home_goals"],m["away_goals"]) for m in rows
                     if m["season"] <= report["training_seasons"][-1])
    if sum(counts.values()) != report["train_matches"]:
        raise ValueError("Training scoreline sample does not match benchmark")
    support = sorted(set(counts)|{(a,h) for h,a in counts})
    scores = np.asarray(support,dtype=np.int16)
    outcomes = np.sign(scores[:,0]-scores[:,1])+1
    weights = np.asarray([counts[s] for s in support],dtype=float)
    totals = np.bincount(outcomes,weights=weights,minlength=3)
    if np.any(totals==0):
        raise ValueError("Training scoreline sample lacks an outcome class")
    conditional = weights / totals[outcomes]
    order = {s:i for i,s in enumerate(support)}
    reverse = [order[(a,h)] for h,a in support]
    n = len(clubs)
    def table(neutral):
        x = np.asarray([state.features(h,a,neutral) for h in clubs for a in clubs])
        probabilities = predict_candidate(model,x).reshape(n,n,3)
        return probabilities[:,:,outcomes]*conditional
    normal, neutral = table(False), table(True)
    neutral = .5*(neutral+neutral.transpose(1,0,2)[:,:,reverse])
    return scores, normal, neutral


def _draw_scores(rng, cdf, scores, home, away):
    ix=(rng.random(len(home))[:,None]>=cdf[home,away]).sum(axis=1)
    return scores[np.minimum(ix,len(scores)-1)]


def _score_sample(scores):
    return [int(v) for v in scores]


def _tie(rng, a, b, scores, normal_cdf, neutral_cdf, normal_means, neutral_means, final):
    # All outputs in A/B orientation except the individual leg score arrays.
    first = _draw_scores(rng,neutral_cdf if final else normal_cdf,scores,a,b)
    second = None if final else _draw_scores(rng,normal_cdf,scores,b,a)
    aggregate = first.copy()
    if second is not None:
        aggregate += second[:,::-1]
    extra = np.zeros_like(aggregate)
    tied = aggregate[:,0]==aggregate[:,1]
    # Heuristic: independent 30-minute Poisson goals; second-leg venue (or neutral final).
    if tied.any():
        means = neutral_means[a[tied],b[tied]] if final else normal_means[b[tied],a[tied]][:,::-1]
        extra[tied] = rng.poisson(means/3)
        aggregate += extra
    penalties = aggregate[:,0]==aggregate[:,1]
    a_wins = aggregate[:,0]>aggregate[:,1]
    a_wins[penalties]=rng.random(int(penalties.sum()))<.5
    return np.where(a_wins,a,b),first,second,aggregate,extra,tied,penalties


def simulate(clubs, trials=10000, seed=42):
    if len(clubs) not in SIZES or len(set(clubs))!=len(clubs):
        raise ValueError("Select 4, 8 or 16 distinct clubs in bracket order")
    if any(not isinstance(c,str) for c in clubs):
        raise ValueError("Club names must be strings")
    if type(trials) is not int or not 1000<=trials<=20000:
        raise ValueError("Trials must be an integer from 1,000 to 20,000")
    if type(seed) is not int or not 0<=seed<=2**32-1:
        raise ValueError("Seed must be a 32-bit unsigned integer")
    rows, _, codes, model, report, state = resources()
    if any(c not in codes for c in clubs):
        raise ValueError("Unknown Champions League club")
    scores, normal, neutral = score_distributions(rows,report,model,state,clubs)
    def cdf(dist):
        result=np.cumsum(dist,axis=-1)
        result[:,:,-1]=1.0
        return result
    normal_cdf, neutral_cdf = cdf(normal),cdf(neutral)
    normal_means, neutral_means = normal@scores, neutral@scores
    rng = np.random.default_rng(seed)
    n=len(clubs)
    active=np.broadcast_to(np.arange(n,dtype=np.int16),(trials,n)).copy()
    reached={}
    sample=[]
    opening=[]
    while active.shape[1]>1:
        size=active.shape[1]
        stage=STAGES[size]
        reached[stage]=np.bincount(active.ravel(),minlength=n)
        winners=[]
        ties=[]
        for col in range(0,size,2):
            a,b=active[:,col],active[:,col+1]
            win,first,second,aggregate,extra,tied,penalties=_tie(
                rng,a,b,scores,normal_cdf,neutral_cdf,normal_means,neutral_means,size==2)
            winners.append(win)
            first_team,second_team=clubs[int(a[0])],clubs[int(b[0])]
            legs=[{"home":first_team,"away":second_team,"score_90":_score_sample(first[0]),"neutral":size==2}]
            if second is not None:
                legs.append({"home":second_team,"away":first_team,"score_90":_score_sample(second[0]),"neutral":False})
            ties.append({"team_a":first_team,"team_b":second_team,"winner":clubs[int(win[0])],"legs":legs,
                         "aggregate":_score_sample(aggregate[0]),"extra_time":_score_sample(extra[0]) if tied[0] else None,
                         "decider":"penalties" if penalties[0] else "extra_time" if tied[0] else "regulation" if size==2 else "aggregate"})
            if size==n:
                chance=float((win==a).mean())
                opening.append({"team_a":first_team,"team_b":second_team,"a_advance":chance,"b_advance":1-chance})
        sample.append({"round":stage,"ties":ties})
        active=np.column_stack(winners)
    won=np.bincount(active[:,0],minlength=n)
    stages=list(reached)
    probabilities=[]
    for i,club in enumerate(clubs):
        p=float(won[i]/trials)
        probabilities.append({"club":club,"elo":round(state.elo[club],1),"last_seen":state.last_seen[club],
                              "reach":{s:float(reached[s][i]/trials) for s in stages},"champion":p,
                              "titles":int(won[i]),"mc_standard_error":math.sqrt(p*(1-p)/trials)})
    probabilities.sort(key=lambda p:(-p["champion"],p["club"]))
    return {"mode":"hypothetical_knockout","data_as_of":rows[-1]["date"],"clubs":list(clubs),"model":report["recommended_label"],
            "trials":trials,"seed":seed,"rounds":stages,"probabilities":probabilities,"opening_ties":opening,
            "sample_bracket":sample,"sample_champion":clubs[int(active[0,0])],"scoreline_sample":report["train_matches"],
            "worst_case_mc_margin_pp":100*1.96*.5/math.sqrt(trials),
            "assumptions":["Hypothetical fixed bracket, not the official 2026/27 draw or a league-stage forecast.",
                "Frozen UCL strength through the last imported result. Regulation scorelines combine outcome probabilities with training-only score frequencies conditional on the outcome.",
                "Two legs through the semi-finals, one neutral final. No away-goals rule. No reseeding or rating updates within simulated tournaments.",
                "Tied aggregates: heuristic extra time (one-third of estimated 90-minute goal means), then equal penalty-shootout chances.",
                "Tournament and scoreline probabilities are not independently validated; Monte Carlo error does not measure model uncertainty."]}
