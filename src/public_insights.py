"""Server-side counterpart to the public browser's exact numerical inference."""
from math import factorial

from src.ucl.public_prediction import features, winner_only
from src.public_model_lab import model_probabilities
from src.ucl.data import ALIASES as UCL_ALIASES
from src.public_domestic import FRENCH_ALIASES


def fixture_link(code, model, match):
    """Exact archive names or reviewed competition-specific source aliases only.

    No fuzzy matching, inferred promotions, cross-league lookup or provider
    identity claims. Unknown or ambiguous clubs remain schedule-only.
    """
    aliases = UCL_ALIASES if code == "ucl" else FRENCH_ALIASES if code == "fr" else {}
    def resolve(value):
        candidates = {name for name in (value, aliases.get(value)) if name in model["teams"]}
        return next(iter(candidates)) if len(candidates) == 1 else None
    home, away = resolve(match["home"]), resolve(match["away"])
    if not home or not away or home == away:
        return None
    return {"home":home,"away":away,"data_as_of":model["data_as_of"]}


def explanation(model, home, away, neutral=False, decisive=False):
    """All 32 coalitions, equal-strength neutral reference, probability space."""
    if type(decisive) is not bool:
        raise ValueError("Invalid prediction mode")
    if home == away or home not in model["teams"] or away not in model["teams"] or type(neutral) is not bool:
        raise ValueError("Choose two distinct archived clubs and a valid venue")
    x = features(model["teams"][home], model["teams"][away], neutral)
    standard = model_probabilities(model, x)
    n = len(x) - 1
    all_mask = (1 << n) - 1
    coalitions = []
    for mask in range(all_mask + 1):
        values = [v if i == 0 or mask & (1 << (i-1)) else 0.0 for i, v in enumerate(x)]
        p = model_probabilities(model, values)
        coalitions.append(winner_only(p) if decisive else p)
    contributions = []
    for j, name in enumerate(model["features"][1:]):
        values = [0.0] * 3
        bit = 1 << j
        for mask in range(all_mask + 1):
            if mask & bit:
                continue
            k = mask.bit_count()
            w = factorial(k) * factorial(n-k-1) / factorial(n)
            for outcome in range(3):
                values[outcome] += w * (coalitions[mask | bit][outcome] - coalitions[mask][outcome])
        contributions.append({"feature": name, "values": values})
    p = coalitions[-1]
    favorite = max(range(3), key=p.__getitem__)
    top = sorted(p, reverse=True)
    bins = model["report"]["decisive_reliability" if decisive else "reliability"]
    band = next((b for b in bins if b["low"] <= p[favorite] < b["high"] or b["high"] == p[favorite] == 1), None)
    return {"standard_probabilities": standard, "probabilities": p, "reference": coalitions[0],
            "contributions": contributions, "favorite": None if top[0]-top[1] < 1e-10 else model["classes"][favorite],
            "top_two_gap": top[0]-top[1], "reliability_band": band}


def meetings(model, home, away):
    """Present unordered archived pair data in the user's requested orientation."""
    if home == away or home not in model["teams"] or away not in model["teams"]:
        raise ValueError("Choose two distinct archived clubs")
    a, b = sorted((home, away))
    pair = model["head_to_head"].get(a, {}).get(b)
    if pair is None:
        return {"played": 0, "home_wins": 0, "draws": 0, "away_wins": 0,
                "home_goals": 0, "away_goals": 0, "last_seen": None}
    first, second = ("a", "b") if home == a else ("b", "a")
    return {"played": pair["a_wins"]+pair["draws"]+pair["b_wins"],
            "home_wins": pair[first+"_wins"], "draws": pair["draws"], "away_wins": pair[second+"_wins"],
            "home_goals": pair[first+"_goals"], "away_goals": pair[second+"_goals"], "last_seen": pair["last_seen"]}
