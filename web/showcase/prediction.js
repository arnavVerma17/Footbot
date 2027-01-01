"use strict";

// Pure inference: no network, DOM, external dependency or executable model file.
(() => {
  function predict(model, home, away, neutral = false) {
    if (!["ucl-public-logistic-v2", "domestic-public-logistic-v1"].includes(model?.version) || home === away || typeof neutral !== "boolean" ||
        !Object.hasOwn(model.teams, home) || !Object.hasOwn(model.teams, away)) {
      throw new Error("Choose two different archived clubs and a valid venue.");
    }
    const h = model.teams[home], a = model.teams[away];
    const features = [1, (h.elo-a.elo)/200, Number(!neutral),
      (h.points_per_game-a.points_per_game)/2, (h.goal_difference-a.goal_difference)/2,
      (Math.log1p(h.games)-Math.log1p(a.games))/3];
    const softmax = x => {
      const logits = model.weights.map(row => row.reduce((sum, w, j) => sum + w * x[model.columns[j]], 0));
      const max = Math.max(...logits);
      const exps = logits.map(x => Math.exp(x-max));
      const total = exps.reduce((a,b) => a+b,0);
      return exps.map(x => x/total);
    };
    let p = softmax(features);
    if (neutral) {
      const [intercept, elo, venue, points, goals, games] = features;
      const reverse = softmax([intercept, -elo, venue, -points, -goals, -games]);
      p = p.map((value,i) => (value + reverse[2-i])/2);
    }
    if (p.length !== 3 || p.some(x => !Number.isFinite(x) || x < 0 || x > 1)) {
      throw new Error("Prediction model unavailable.");
    }
    return p;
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
  const engine = Object.freeze({predict, wholePercent, winnerOnly});
  if (typeof module === "object" && module.exports) module.exports = engine;
  else window.FOOTBOT_PREDICT = engine;
})();
