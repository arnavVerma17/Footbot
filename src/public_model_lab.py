"""Small, deterministic multiclass gradient-boosted trees on verified archives.

This is a dependency-free public model, not the private XGBoost artifact.
Each boosting round fits a shared split to the three softmax residuals. Only
training outcomes fit the predictor; validation selects a convex blend and
the recommendation. Test results are retrospective and never select models.
"""

import math

from src.ucl.public_prediction import (FEATURES, decisive_metrics, metrics,
    predict_probabilities, reliability, replay, winner_only)

ROUNDS = 24
SHRINKAGE = .18
VERSION = "public-stump-boost-v1"


def softmax(scores):
    top = max(scores)
    values = [math.exp(v - top) for v in scores]
    return [v / sum(values) for v in values]


def fit_boost(train, prior):
    """Fit vector-valued decision stumps to multinomial deviance residuals."""
    n = len(train)
    if n < 40 or any(v <= 0 for v in prior):
        raise ValueError("Insufficient training coverage")
    x, labels = [v[1] for v in train], [v[2] for v in train]
    initial = [math.log(v) for v in prior]
    scores = [initial[:] for _ in x]
    # Sorted feature order and split candidates never depend on outcomes.
    candidates = []
    for j in range(1, len(FEATURES)):
        order = sorted(range(n), key=lambda i: x[i][j])
        cuts = {i for i in range(10, n-9) if x[order[i-1]][j] < x[order[i]][j]}
        if cuts:
            quantiles = {min(cuts, key=lambda i: (abs(i-n*q/8), i)) for q in range(1,8)}
            candidates.append((j, order, quantiles))
    stumps = []
    for _ in range(ROUNDS):
        residuals = [[int(y == k)-p for k,p in enumerate(softmax(s))] for s,y in zip(scores,labels)]
        total = [sum(r[k] for r in residuals) for k in range(3)]
        best = None
        for j, order, cuts in candidates:
            left = [0.0]*3
            for i, index in enumerate(order, 1):
                r = residuals[index]
                for k in range(3):
                    left[k] += r[k]
                if i not in cuts:
                    continue
                right = [total[k]-left[k] for k in range(3)]
                gain = sum(v*v/i for v in left)+sum(v*v/(n-i) for v in right)
                if best is None or gain > best[0]:
                    threshold = (x[order[i-1]][j]+x[order[i]][j])/2
                    best = (gain, j, threshold, [SHRINKAGE*v/i for v in left],
                            [SHRINKAGE*v/(n-i) for v in right])
        if best is None:
            break
        _, j, threshold, left, right = best
        stumps.append((j, threshold, left, right))
        for row, score in zip(x,scores):
            leaf = left if row[j] <= threshold else right
            for k in range(3):
                score[k] += leaf[k]
    return {"initial":initial,"stumps":stumps}


def boosted_probabilities(boost, x):
    def one(row):
        score = list(boost["initial"])
        for j, threshold, left, right in boost["stumps"]:
            leaf = left if row[j] <= threshold else right
            for k in range(3):
                score[k] += leaf[k]
        return softmax(score)
    p = one(x)
    if x[2] == 0:
        q = one((x[0],-x[1],x[2],-x[3],-x[4],-x[5]))
        p = [(p[k]+q[2-k])/2 for k in range(3)]
    return p


def model_probabilities(model, x):
    kind = model.get("kind", "logistic")
    if kind == "logistic":
        return predict_probabilities(model["weights"],model["columns"],x)
    p = boosted_probabilities(model["boost"],x)
    if kind == "boosted":
        return p
    if kind != "ensemble":
        raise ValueError("Unknown model kind")
    q = predict_probabilities(model["weights"],model["columns"],x)
    w = model["boost_weight"]
    return [(1-w)*a+w*b for a,b in zip(q,p)]


def variants(rows, base):
    """Use exactly the base model's chronological partitions and club state."""
    examples, state = replay(rows)
    validation_season = base["report"]["validation_season"]
    train = [v for v in examples if v[0] < validation_season]
    val = [v for v in examples if v[0] == validation_season]
    test = [v for v in examples if v[0] > validation_season]
    if (len(train),len(val),len(test)) != (base["report"]["train_matches"],base["report"]["validation"]["matches"],base["report"]["test"]["matches"]) or any(state.context(c)!=v for c,v in base["teams"].items()):
        raise ValueError("Model lab and verified archive differ")
    prior = [sum(y==k for _,_,y in train)/len(train) for k in range(3)]
    boost = fit_boost(train,prior)
    boosted = {**base,"kind":"boosted","boost":boost,"version":VERSION,"label":"Gradient-boosted trees"}
    ensemble = {**base,"kind":"ensemble","boost":boost,"version":"public-logistic-boost-blend-v1","label":"Logistic + boosted ensemble"}
    def score(model):
        return metrics(val,lambda x:model_probabilities(model,x))
    weight = min((.25,.5,.75),key=lambda w:score({**ensemble,"boost_weight":w})["log_loss"])
    ensemble["boost_weight"] = weight
    result = {"logistic":base,"boosted":boosted,"ensemble":ensemble}
    for key, model in result.items():
        if key == "logistic":
            continue
        predict = lambda x:model_probabilities(model,x)
        model["report"] = {**base["report"], "validation":score(model),"test":metrics(test,predict),
            "decisive_test":decisive_metrics(test,predict),"reliability":reliability(test,predict),
            "decisive_reliability":reliability([v for v in test if v[2]!=1],lambda x:winner_only(predict(x))),
            "candidate_validation":[]}
    recommended = min(result,key=lambda k:result[k]["report"]["validation"]["log_loss"])
    return {"models":result,"recommended":recommended}


def public_metadata(lab):
    """No fitted tree values, logistic weights, head-to-head or team contexts."""
    return {"recommended":lab["recommended"],"models":{key:{**{k:model[k] for k in (
        "label","version","snapshot_sha256","data_as_of","classes","features","report")},
        "teams":dict.fromkeys(model["teams"])} for key,model in lab["models"].items()}}
