"use strict";

// Pure inference: no network, DOM, external dependency or executable model file.
(() => {
  function matchupFeatures(model, home, away, neutral) {
    if (!["ucl-public-logistic-v2", "domestic-public-logistic-v1"].includes(model?.version) || home === away || typeof neutral !== "boolean" ||
        !Object.hasOwn(model.teams, home) || !Object.hasOwn(model.teams, away)) {
      throw new Error("Choose two different archived clubs and a valid venue.");
    }
    const h = model.teams[home], a = model.teams[away];
    return [1, (h.elo-a.elo)/200, Number(!neutral),
      (h.points_per_game-a.points_per_game)/2, (h.goal_difference-a.goal_difference)/2,
      (Math.log1p(h.games)-Math.log1p(a.games))/3];
  }
  function evaluate(model, features) {
    const softmax = x => {
      const logits = model.weights.map(row => row.reduce((sum, w, j) => sum + w * x[model.columns[j]], 0));
      const max = Math.max(...logits);
      const exps = logits.map(x => Math.exp(x-max));
      const total = exps.reduce((a,b) => a+b,0);
      return exps.map(x => x/total);
    };
    let p = softmax(features);
    if (features[2] === 0) {
      const [intercept, elo, venue, points, goals, games] = features;
      const reverse = softmax([intercept, -elo, venue, -points, -goals, -games]);
      p = p.map((value,i) => (value + reverse[2-i])/2);
    }
    if (p.length !== 3 || p.some(x => !Number.isFinite(x) || x < 0 || x > 1)) {
      throw new Error("Prediction model unavailable.");
    }
    return p;
  }
  function predict(model, home, away, neutral = false) {
    return evaluate(model, matchupFeatures(model, home, away, neutral));
  }
  function winnerOnly(p) {
    if (!Array.isArray(p) || p.length !== 3 || p.some(v => !Number.isFinite(v) || v < 0 || v > 1)) {
      throw new Error("Invalid outcome probabilities.");
    }
    const total = p[0]+p[2];
    if (total <= 0) throw new Error("No decisive outcome has positive probability.");
    return [p[0]/total, 0, p[2]/total];
  }
  function wholePercent(p) {
    const raw = p.map(x => x * 100);
    const values = raw.map(Math.floor);
    const order = [0, 1, 2].sort((a,b) => (raw[b]-values[b])-(raw[a]-values[a]) || a-b);
    const remaining = 100 - values.reduce((a,b) => a+b,0);
    for (let i=0; i<remaining; i++) values[order[i]]++;
    return values;
  }

  // Exact Shapley values in probability space for five factors. Missing
  // differences are set to zero; the venue reference is neutral. Evaluate
  // each of the 32 coalitions using the actual deployed inference policy.
  // This is a model/reference comparison, not a causal football analysis.
  function explain(model, home, away, neutral = false, decisive = false) {
    if (typeof decisive !== "boolean") throw new Error("Invalid prediction mode.");
    const x = matchupFeatures(model, home, away, neutral);
    const n = x.length - 1, size = 1 << n;
    const coalitions = Array.from({length:size}, (_, mask) => {
      const features = x.map((v,i) => i === 0 || (mask & (1 << (i-1))) ? v : 0);
      const p = evaluate(model, features);
      return decisive ? winnerOnly(p) : p;
    });
    const factorial = [1,1,2,6,24,120];
    const contributions = x.slice(1).map((_,j) => {
      const bit = 1 << j, values = [0,0,0];
      for (let mask=0; mask<size; mask++) {
        if (mask & bit) continue;
        const k = mask.toString(2).replace(/0/g, "").length;
        const w = factorial[k] * factorial[n-k-1] / factorial[n];
        for (let outcome=0; outcome<3; outcome++) {
          values[outcome] += w * (coalitions[mask|bit][outcome] - coalitions[mask][outcome]);
        }
      }
      return {feature: model.features[j+1], values};
    });
    return {reference:coalitions[0], probabilities:coalitions[size-1], contributions};
  }
  function meetings(model, home, away) {
    matchupFeatures(model, home, away, false);
    // Use both possible key orientations rather than depending on JS and
    // Python agreeing on the collation of every Unicode club name.
    const lookup = (a,b) => Object.hasOwn(model.head_to_head, a) && Object.hasOwn(model.head_to_head[a], b) ? model.head_to_head[a][b] : null;
    const forward = lookup(home,away), pair = forward || lookup(away,home);
    if (!pair) return {played:0, homeWins:0, draws:0, awayWins:0, homeGoals:0, awayGoals:0, lastSeen:null};
    return {played:pair.a_wins+pair.draws+pair.b_wins, homeWins:forward?pair.a_wins:pair.b_wins,
      draws:pair.draws, awayWins:forward?pair.b_wins:pair.a_wins,
      homeGoals:forward?pair.a_goals:pair.b_goals, awayGoals:forward?pair.b_goals:pair.a_goals, lastSeen:pair.last_seen};
  }
  const engine = Object.freeze({predict, wholePercent, winnerOnly, explain, meetings});
  if (typeof module === "object" && module.exports) module.exports = engine;
  else window.FOOTBOT_PREDICT = engine;
})();
