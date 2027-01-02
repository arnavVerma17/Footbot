"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const data = window.FOOTBOT_ARCHIVE;
  const workspace = document.documentElement.dataset.workspace;
  const leaguePage = document.documentElement.dataset.league;
  // Preserve old shared links to the hosted single-page dashboard.
  const legacy = {"#predict":"/predict","#performance":"/models#performance","#model-lab":"/models","#leagues":"/leagues","#fixtures":"/fixtures","#season":"/champions-league","#results":"/champions-league#results","#compare":"/champions-league#compare","#champions":"/champions-league#champions","#score-lab":"/tactics","#tournament-lab":"/tournaments","#monitor-lab":"/monitoring"};
  if (workspace === "overview" && Object.hasOwn(legacy,window.location.hash)) {
    window.location.replace(legacy[window.location.hash]); return;
  }
  const text = (id, value) => { $(id).textContent = String(value); };
  const node = (tag, value, className) => {
    const element = document.createElement(tag);
    if (value !== undefined) element.textContent = String(value);
    if (className) element.className = className;
    return element;
  };
  const setOptions = (id, choices) => {
    $(id).replaceChildren(...choices.map(choice => {
      const option = node("option", choice[1]);
      option.value = choice[0];
      return option;
    }));
  };
  const date = stamp => new Intl.DateTimeFormat("en-GB", {day:"numeric",month:"short",year:"numeric",timeZone:"UTC"}).format(new Date(stamp + "T00:00:00Z"));
  const score = pair => pair.join(" – ");
  const decider = match => match.penalties ? `${score(match.penalties)} pens` : match.extra_time ? "Extra time" : "—";
  const initials = name => name.split(/\s+/).slice(0, 2).map(part => part[0]).join("").toUpperCase();
  const normal = value => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
  const includes = (value, query) => normal(value).includes(normal(query));
  const row = (values, highlighted = -1) => {
    const tr = node("tr");
    values.forEach((value, index) => tr.append(node("td", value, index === highlighted ? "points" : undefined)));
    return tr;
  };
  const empty = (body, count, message) => {
    const tr = node("tr");
    const td = node("td", message, "empty");
    td.colSpan = count;
    tr.append(td); body.replaceChildren(tr);
  };
  if (!data || data.schema !== 3 || !data.seasons.length || !data.domestic_history) {
    text("load-status", "Archive unavailable. Rebuild the verified static bundle.");
    return;
  }
  let season = data.seasons[0];
  let page = 0;
  const pageSize = 18;
  const allMatches = data.seasons.flatMap(item => item.matches).sort((a,b) => b.date.localeCompare(a.date));

  function renderStandings() {
    const query = $("standing-search").value;
    const group = $("group-select").value;
    const items = season.performance.filter(item => includes(item.club, query) && (!season.grouped || group === "all" || item.group === group));
    const body = $("standing-body");
    body.replaceChildren(...items.map(item => row([
      item.rank, item.club, ...(season.grouped ? [item.group] : []), item.played, item.wins,
      item.draws, item.losses, item.gf, item.ga, item.gd, item.points
    ], season.grouped ? 10 : 9)));
    if (!items.length) empty(body, season.grouped ? 11 : 10, "No clubs match these filters.");
    text("standing-count", `${items.length} of ${season.performance.length} clubs`);
  }

  function renderMatches() {
    const query = $("match-search").value;
    const stage = $("stage-select").value;
    const matches = season.matches.filter(m => (stage === "all" || stage === m.stage) && (includes(m.home, query) || includes(m.away, query)));
    page = Math.max(0, Math.min(page, Math.ceil(matches.length / pageSize) - 1));
    const start = page * pageSize;
    const body = $("match-body");
    body.replaceChildren(...matches.slice(start, start + pageSize).map(m => row([date(m.date), m.stage, m.home, score(m.final_score), m.away, decider(m)], 3)));
    if (!matches.length) empty(body, 6, "No matches match these filters.");
    text("match-count", matches.length ? `${start + 1}–${Math.min(start + pageSize, matches.length)} of ${matches.length} results` : "0 results");
    $("prev-page").disabled = page === 0;
    $("next-page").disabled = start + pageSize >= matches.length;
  }

  function renderSeason() {
    season = data.seasons.find(item => item.season === $("season-select").value) || data.seasons[0];
    const final = season.final, summary = season.summary;
    text("season-heading", season.season.replace("-", "–"));
    text("final-date", date(final.date));
    text("final-home", final.home); text("final-away", final.away);
    text("home-initial", initials(final.home)); text("away-initial", initials(final.away));
    text("final-score", score(final.final_score));
    text("final-detail", final.penalties ? `${score(final.penalties)} penalties` : final.extra_time ? "After extra time" : "Full time");
    text("season-winner", summary.champion); text("season-matches", summary.matches); text("season-clubs", summary.clubs);
    text("season-dates", `${date(summary.start)} – ${date(summary.end)}`);
    text("standing-title", `${season.stage} performance`); text("standing-note", season.note);
    $("group-field").hidden = !season.grouped; $("group-column").hidden = !season.grouped;
    const groups = [...new Set(season.performance.map(item => item.group))].filter(Boolean).sort();
    setOptions("group-select", [["all", "All groups"], ...groups.map(group => [group, `Group ${group}`])]);
    setOptions("stage-select", [["all", "All stages"], ...season.stages.map(s => [s,s])]);
    $("match-search").value = ""; $("standing-search").value = ""; page = 0;
    renderStandings(); renderMatches();
  }

  function clubRecord(name) {
    const result = {played:0,wins:0,draws:0,losses:0,gf:0,ga:0};
    for (const m of allMatches) {
      if (m.home !== name && m.away !== name) continue;
      const [gf,ga] = m.home === name ? [m.home_goals,m.away_goals] : [m.away_goals,m.home_goals];
      result.played++; result.gf += gf; result.ga += ga;
      if (gf > ga) result.wins++; else if (gf === ga) result.draws++; else result.losses++;
    }
    return result;
  }
  function renderClub(target, name) {
    const record = clubRecord(name);
    const rate = record.played ? Math.round(100 * record.wins / record.played) : 0;
    $(target).replaceChildren(node("strong",name), node("b", `${rate}%`), node("span", "Archive win rate"),
      node("span", `${record.wins} W · ${record.draws} D · ${record.losses} L`), node("span", `${record.played} played · ${record.gf} GF / ${record.ga} GA`));
  }
  function renderComparison() {
    const a = $("club-a").value, b = $("club-b").value;
    if (a === b) {
      text("compare-message", "Choose two different clubs.");
      ["compare-a","compare-b","compare-centre","meetings"].forEach(id => $(id).replaceChildren());
      return;
    }
    text("compare-message", "");
    renderClub("compare-a", a); renderClub("compare-b", b);
    const meetings = allMatches.filter(m => (m.home === a && m.away === b) || (m.home === b && m.away === a));
    let aw = 0, bw = 0, draws = 0;
    for (const m of meetings) {
      const diff = (m.home_goals - m.away_goals) * (m.home === a ? 1 : -1);
      if (diff > 0) aw++; else if (diff < 0) bw++; else draws++;
    }
    $("compare-centre").replaceChildren(node("span", "Head-to-head"),node("b", `${meetings.length}`),node("span", "Archive meetings"),node("span", `${aw} W · ${draws} D · ${bw} W`));
    $("meetings").replaceChildren(...meetings.slice(0, 8).map(m => {
      const entry = node("div",undefined,"meeting");
      entry.append(node("span",date(m.date)),node("span",m.home),node("b",score([m.home_goals,m.away_goals])),node("span",m.away)); return entry;
    }));
    if (!meetings.length) $("meetings").append(node("p", "No recorded meetings in this archive.", "muted"));
    else if (meetings.length > 8) $("meetings").append(node("p", `Showing the eight most recent of ${meetings.length} meetings.`, "muted"));
  }

  function initPrediction() {
    let model = data.prediction;
    const engine = window.FOOTBOT_PREDICT;
    const server = document.documentElement.dataset.inference === "server";
    const client = window.FOOTBOT_SERVER;
    const lab = server ? data.model_lab : null;
    if (!model || !engine || server && !client || Boolean(model.weights) === server || model.snapshot_sha256 !== data.snapshot_sha256 || model.data_as_of !== data.data_as_of) {
      throw new Error("Prediction unavailable. Reload the verified bundle.");
    }
    let generation = 0, pending = null, latest = null;
    const competitions = [["ucl", "Champions League"], ...Object.entries(data.domestic_predictions || {}).map(([code, item]) => [code, item.label])];
    setOptions("pred-competition", competitions);
    const pct = value => `${(100 * value).toFixed(1)}%`;
    const renderEvidence = () => {
      const report = model.report, decisive = $("pred-mode").value === "decisive";
      const test = decisive ? report.decisive_test : report.test;
      const baseline = decisive ? report.decisive_baseline_test : report.baseline_test;
      text("pred-model-description", `${model.label} · ${report.train_matches.toLocaleString("en-US")} training matches (${report.training_seasons.join(" to ")}); ${report.validation.matches} validation matches (${report.validation_season}). Snapshot: ${date(model.data_as_of)}.`);
      text("pred-eval-scope", decisive ? "Evaluation on held-out decisive 90-minute matches only; not extra-time or penalty outcomes." : "Evaluation on all held-out 90-minute matches.");
      text("pred-accuracy", pct(test.accuracy));
      text("pred-baseline-acc", `Frequency baseline: ${pct(baseline.accuracy)}`);
      text("pred-logloss", test.log_loss.toFixed(3));
      text("pred-baseline-loss", `Frequency baseline: ${baseline.log_loss.toFixed(3)}`);
      text("pred-brier", test.brier_score.toFixed(3));
      text("pred-baseline-brier", `Frequency baseline: ${baseline.brier_score.toFixed(3)}`);
      text("pred-test-matches", test.matches);
      text("pred-test-period", report.test_seasons.join(" & "));
    };

    const showError = (message, retry = false) => {
      text("pred-error", message); $("pred-error").hidden = false; $("pred-result").hidden = true;
      $("pred-retry").hidden = !retry;
    };
    const context = (target, name, info) => {
      $(target).replaceChildren(node("strong", name), node("span", `${Math.round(info.elo)} Elo · ${info.recent_matches} recent archived matches`),
        node("span", `${info.games} total · Last seen ${date(info.last_seen)}`));
    };
    const pp = value => `${Math.abs(value*100)<.05 ? "0.0" : (value*100).toFixed(1)} pp`;
    const driverLabels = ["Elo strength", "Venue", "Recent points", "Recent goal difference", "Archive experience"];
    const renderExplanation = (decisive, result, labels, favored, tied) => {
      const p = result.probabilities, explanation = result.explanation;
      const select = $("pred-explain-outcome");
      select.querySelector('option[value="1"]').disabled = decisive;
      if (decisive && select.value === "1") select.value = "favorite";
      const selected = select.value === "favorite" ? favored : Number(select.value);
      text("pred-reference", pct(explanation.reference[selected]));
      text("pred-explained-probability", pct(explanation.probabilities[selected]));
      const sorted = [...p].sort((a,b) => b-a);
      text("pred-margin", pp(sorted[0]-sorted[1]));
      text("pred-explain-note", `Showing ${labels[selected]}.${tied && select.value === "favorite" ? " Top outcomes are tied; select either outcome to inspect its explanation." : ""} ${decisive ? "Conditional winner-only probabilities." : "Three-outcome probabilities."}`);
      const drivers = explanation.contributions.map((item, i) => ({label:driverLabels[i], value:item.values[selected]}))
        .sort((a,b) => Math.abs(b.value)-Math.abs(a.value));
      const max = Math.max(.001, ...drivers.map(item => Math.abs(item.value)));
      $("pred-drivers").replaceChildren(...drivers.map(item => {
        const entry = node("div",undefined,"driver-row");
        const value = item.value, direction = Math.abs(value)<.0005 ? "flat" : value>0 ? "positive" : "negative";
        const magnitude = node("meter",undefined,`driver-meter ${direction}`);
        magnitude.min = 0; magnitude.max = max; magnitude.value = Math.abs(value);
        magnitude.setAttribute("aria-hidden","true");
        entry.append(node("span",item.label),magnitude,node("strong",`${direction === "positive" ? "+" : ""}${pp(value)}`,direction));
        return entry;
      }));
      const bin = result.reliability;
      text("pred-reliability-value", bin?.matches ? pct(bin.accuracy) : "—");
      text("pred-reliability", bin?.matches ? `Top-outcome band ${Math.round(bin.low*100)}–${Math.round(bin.high*100)}%: ${bin.matches} held-out matches; mean predicted ${pct(bin.mean_probability)}.${bin.matches<30 ? " Small sample; interpret cautiously." : ""}` : "No held-out matches in this probability band; reliability is unavailable.");
    };
    const renderMatchup = (home, away, result) => {
      const comparison = (name, side) => {
        const info = result.contexts[name], card = node("article",undefined,`team-insight ${side}`);
        const form = node("div",undefined,"form-strip");
        form.setAttribute("aria-label","Recent regulation results, oldest first");
        for (const result of info.recent_form) {
          const chip = node("span",result,`form-${result.toLowerCase()}`);
          chip.title = {W:"Win",D:"Draw",L:"Loss"}[result]; form.append(chip);
        }
        if (!info.recent_form.length) form.append(node("span","No archived form","muted"));
        const metric = (label, value) => {
          const entry = node("div",undefined,"team-metric"); entry.append(node("span",label),node("strong",value)); return entry;
        };
        card.append(node("h4",name),node("p",`Last ${info.recent_matches} results · oldest to newest`,"fineprint"),form,
          metric("Elo rating",Math.round(info.elo)),metric("Smoothed points / game",info.points_per_game.toFixed(2)),
          metric("Smoothed goal difference / game",`${info.goal_difference>0 ? "+" : ""}${info.goal_difference.toFixed(2)}`),metric("Archived matches",info.games));
        return card;
      };
      $("pred-team-comparison").replaceChildren(comparison(home,"home"),comparison(away,"away"));
      const h2h = result.meetings;
      text("pred-h2h-summary", h2h.played ? `${h2h.played} archived meetings · Last played ${date(h2h.lastSeen)} · Goals ${h2h.homeGoals}–${h2h.awayGoals} (home selection first)` : "No recorded meetings between these clubs in this competition archive.");
      $("pred-h2h").replaceChildren(...(h2h.played ? [[`${home} wins`,h2h.homeWins],["Draws",h2h.draws],[`${away} wins`,h2h.awayWins]].map(([label,count]) => {
        const entry = node("div"); entry.append(node("span",label),node("strong",count)); return entry;
      }) : []));
    };
    const offlineResult = (home, away, neutral, decisive) => {
      const standard = engine.predict(model, home, away, neutral);
      const p = decisive ? engine.winnerOnly(standard) : standard;
      const bins = decisive ? model.report.decisive_reliability : model.report.reliability;
      const top = Math.max(...p);
      return {standard, probabilities:p, explanation:engine.explain(model,home,away,neutral,decisive),
        contexts:{[home]:model.teams[home],[away]:model.teams[away]},meetings:engine.meetings(model,home,away),
        reliability:bins.find(b=>b.low<=top && (top<b.high || b.high===1 && top===1)) || null};
    };
    const render = async () => {
      const id = ++generation;
      if (pending) pending.abort();
      pending = null; latest = null;
      $("pred-retry").hidden = true;
      $("pred-result").hidden = true;
      renderEvidence();
      const home = $("pred-home").value, away = $("pred-away").value;
      text("pred-source", server ? "Historical API · awaiting selection" : "Browser-only inference · historical snapshot");
      if (home === away) { showError("Choose two different clubs to run the model."); return; }
      const mode = $("pred-mode").value, neutral = $("pred-neutral").checked, decisive = mode === "decisive";
      let timer, controller;
      try {
        let result;
        if (server) {
          text("pred-source", "Historical API · calculating prediction…"); $("pred-error").hidden = true;
          controller = new AbortController(); pending = controller;
          timer = setTimeout(() => controller.abort(), 12000);
          const selection={competition:$("pred-competition").value,home,away,neutral,mode};
          if(lab && $("pred-model").value!=="logistic") selection.model=$("pred-model").value;
          result = await client.predict(selection,model,controller.signal);
          if (id !== generation) return;
          if (controller.signal.aborted) throw new Error("Prediction timed out.");
        } else {
          result = offlineResult(home,away,neutral,decisive);
        }
        const standard = result.standard, p = result.probabilities, shown = engine.wholePercent(p);
        $("pred-draw-card").hidden = decisive;
        $("pred-outcomes").classList.toggle("two-outcomes", decisive);
        $("pred-mode-note").hidden = !decisive;
        text("pred-mode-note", decisive ? `Conditional on no draw. Original model draw chance: ${pct(standard[1])}. This is not a prediction of extra time, penalties or qualification.` : "");
        const labels = [home + " win", "Draw", away + " win"];
        text("pred-home-label", labels[0]); text("pred-away-label", labels[2]);
        ["home", "draw", "away"].forEach((side,i) => {
          text(`pred-${side}-p`, `${shown[i]}%`);
          $(`pred-${side}-meter`).value = shown[i];
        });
        const max = Math.max(...p), favored = p.indexOf(max);
        const tied = p.filter(value => Math.abs(value-max)<1e-10).length>1;
        text("pred-favored", tied ? "Model has no single most likely outcome." : `${decisive ? "Conditional favorite" : "Most likely outcome"}: ${labels[favored]} · ${shown[favored]}%`);
        context("pred-home-context", home, result.contexts[home]); context("pred-away-context", away, result.contexts[away]);
        renderExplanation(decisive, result, labels, favored, tied);
        renderMatchup(home, away, result);
        const thin = [home,away].filter(club => result.contexts[club].games < 8 ||
          Date.parse(model.data_as_of)-Date.parse(result.contexts[club].last_seen)>365*86400000);
        text("pred-staleness", thin.length ? `Limited or older archive history for ${thin.join(" and ")}; interpret probabilities cautiously.` : `All club states are frozen as of ${date(model.data_as_of)}. No squad, transfer or injury updates.`);
        latest = {decisive,result,labels,favored,tied};
        text("pred-source", server ? "FastAPI inference · verified historical snapshot" : "Browser-only inference · historical snapshot");
        $("pred-error").hidden = true; $("pred-result").hidden = false;
      } catch (error) {
        if (id !== generation) return;
        text("pred-source", server ? "Historical API · prediction unavailable" : "Browser-only inference · unavailable");
        showError(server ? (controller?.signal.aborted ? "Prediction timed out. Please retry." : error.message || "Prediction unavailable. Please retry.") : "Prediction unavailable. Reload the verified bundle.",server);
      } finally {
        clearTimeout(timer);
        if (id === generation) pending = null;
      }
    };
    const changeCompetition = () => {
      const code = $("pred-competition").value;
      model = code === "ucl" ? data.prediction : data.domestic_predictions[code].model;
      if (lab) {
        setOptions("pred-model",Object.entries(lab[code].models).map(([key,m])=>[key,m.label+(key===lab[code].recommended?" · recommended":"")]));
        $("pred-model").value="logistic";
      }
      const clubs = Object.keys(model.teams);
      for (const id of ["pred-home", "pred-away"]) setOptions(id, clubs.map(club => [club, club]));
      const defaults = {ucl:["Real Madrid","Liverpool"],en:["Arsenal FC","Liverpool FC"],
        es:["Real Madrid CF","FC Barcelona"],de:["FC Bayern München","Borussia Dortmund"],
        it:["AC Milan","FC Internazionale Milano"],fr:["Paris Saint-Germain FC","Olympique de Marseille"]};
      const pair = defaults[code] || [];
      $("pred-home").value = clubs.includes(pair[0]) ? pair[0] : clubs[0];
      $("pred-away").value = clubs.includes(pair[1]) ? pair[1] : clubs.find(c => c !== $("pred-home").value);
      render();
    };
    ["pred-home", "pred-away", "pred-neutral", "pred-mode"].forEach(id => $(id).addEventListener("change", render));
    $("pred-explain-outcome").addEventListener("change", () => {
      if (latest) renderExplanation(latest.decisive,latest.result,latest.labels,latest.favored,latest.tied);
    });
    $("pred-retry").addEventListener("click",render);
    $("pred-competition").addEventListener("change", changeCompetition);
    if (lab) $("pred-model").addEventListener("change",()=>{
      model=lab[$("pred-competition").value].models[$("pred-model").value];
      render();
    });
    $("pred-swap").addEventListener("click", () => {
      const h = $("pred-home").value; $("pred-home").value = $("pred-away").value; $("pred-away").value = h; render();
    });
    if (workspace === "predict") $("pred-competition").value="en";
    $("pred-lab").hidden = false; changeCompetition();
  }

  function initLeagues() {
    const leagues = data.domestic_history;
    let current;
    const stat = (label,value) => {const el=node("div",undefined,"league-kpi");el.append(node("span",label),node("strong",value));return el;};
    setOptions("league-code", Object.entries(leagues).map(([code,league])=>[code,league.label]));
    function renderTable() {
      const items=current.standings.filter(t=>includes(t.club,$("league-search").value));
      $("league-table-body").replaceChildren(...items.map(t=>row([t.rank,t.club,t.played,t.wins,t.draws,t.losses,t.gf,t.ga,t.gd,t.points],9)));
      if (!items.length) empty($("league-table-body"),10,"No clubs match your search.");
      text("league-count",`${items.length} of ${current.standings.length} clubs`);
    }
    function focus() {
      const club=current.standings.find(t=>t.club===$("league-club").value);
      if (!club) return;
      $("league-club-summary").replaceChildren(node("strong",`${club.club} · #${club.rank}`,"focus-club"),node("p",`${club.points} points · ${club.gf} goals scored · ${club.ga} conceded`,"muted"));
      $("league-venue").replaceChildren(...["home","away"].map(side=>{
        const s=club[side], el=node("div",undefined,"venue-stat");
        const meter=node("meter"); meter.min=0;meter.max=3;meter.value=s.points/s.played;meter.setAttribute("aria-label",`${side} points per game`);
        el.append(node("span",side==="home"?"Home":"Away"),node("strong",`${(s.points/s.played).toFixed(2)} PPG`),meter,node("small",`${s.wins} W · ${s.draws} D · ${s.losses} L`));return el;
      }));
      $("league-recent").replaceChildren(...club.recent.slice().reverse().map(m=>{
        const el=node("div",undefined,"league-match"), outcome=node("span",m.result,`form-pill form-${m.result.toLowerCase()}`);
        const info=node("div");info.append(node("strong",m.opponent),node("small",`${date(m.date)} · ${m.venue}`));
        el.append(outcome,info,node("b",`${m.gf}–${m.ga}`));return el;
      }));
    }
    function renderSeason() {
      const league=leagues[$("league-code").value];
      current=league.seasons.find(s=>s.season===$("league-season").value)||league.seasons[0];
      text("league-coverage",`${league.label} · ${date(current.start)} – ${date(current.end)} · verified historical results`);
      $("league-kpis").replaceChildren(stat("Completed matches",current.matches),stat("Goals per match",(current.goals/current.matches).toFixed(2)),stat("Home wins",`${(100*current.home_wins/current.matches).toFixed(1)}%`),stat("Draws",`${(100*current.draws/current.matches).toFixed(1)}%`));
      $("league-search").value="";setOptions("league-club",current.standings.map(t=>[t.club,t.club]));renderTable();focus();
    }
    function changeLeague() {setOptions("league-season",leagues[$("league-code").value].seasons.map(s=>[s.season,s.season]));renderSeason();}
    if (leaguePage && Object.hasOwn(leagues,leaguePage)) $("league-code").value=leaguePage;
    $("league-code").addEventListener("change",()=>{
      const code=$("league-code").value;
      if(leaguePage && Object.hasOwn(leagues,code) && code!==leaguePage) window.location.assign(`/leagues/${code}`);
      else changeLeague();
    });$("league-season").addEventListener("change",renderSeason);
    $("league-search").addEventListener("input",renderTable);$("league-club").addEventListener("change",focus);changeLeague();
  }

  function initPerformance() {
    const models={ucl:{label:"Champions League",model:data.prediction},...data.domestic_predictions};
    const fmt=v=>`${(v*100).toFixed(1)}%`;
    const delta=v=>`${v>0?"+":""}${(v*100).toFixed(1)} pp`;
    setOptions("performance-competition",Object.entries(models).map(([code,item])=>[code,item.label]));
    if(workspace === "models") $("performance-competition").value="en";
    function render() {
      const decisive=$("performance-mode").value==="decisive";
      const keys=decisive?["decisive_test","decisive_baseline_test","decisive_reliability"]:["test","baseline_test","reliability"];
      text("performance-scope",decisive?"Held-out non-draw regulation-time matches only. Draws are excluded from this conditional evaluation, not predicted as impossible.":"Held-out regulation-time matches, including draws. The model was selected using earlier chronological validation.");
      $("performance-body").replaceChildren(...Object.values(models).map(({label,model})=>{
        const r=model.report, test=r[keys[0]], baseline=r[keys[1]];
        return row([label,r.test_seasons.join(" / "),test.matches,fmt(test.accuracy),fmt(baseline.accuracy),delta(test.accuracy-baseline.accuracy),`${test.log_loss.toFixed(3)} / ${baseline.log_loss.toFixed(3)}`,`${test.brier_score.toFixed(3)} / ${baseline.brier_score.toFixed(3)}`]);
      }));
      const report=models[$("performance-competition").value].model.report;
      $("performance-calibration").replaceChildren(...report[keys[2]].map(bin=>{
        const range=`${Math.round(100*bin.low)}–${Math.round(100*bin.high)}%`;
        return row([range,bin.matches,bin.matches?fmt(bin.mean_probability):"—",bin.matches?fmt(bin.accuracy):"—",bin.matches?delta(bin.accuracy-bin.mean_probability):"—"]);
      }));
      text("performance-calibration-note","Gap = observed accuracy minus mean probability. Empty bands have no estimate; bands with fewer than 30 matches are unstable. The last band includes 100%.");
    }
    $("performance-mode").addEventListener("change",render);$("performance-competition").addEventListener("change",render);render();
  }

  function initModelLab() {
    if (document.documentElement.dataset.inference!=="server" || !data.model_lab) return;
    const lab=data.model_lab;
    setOptions("model-lab-competition",[["ucl","Champions League"],...Object.entries(data.domestic_predictions).map(([code,item])=>[code,item.label])]);
    if(workspace === "models") $("model-lab-competition").value="en";
    const render=()=>{
      const selection=lab[$("model-lab-competition").value], models=selection.models;
      const chosen=models[selection.recommended], report=chosen.report, decisive=$("model-lab-mode").value==="decisive";
      text("model-lab-recommended",chosen.label);text("model-lab-period",report.test_seasons.join(" / "));text("model-lab-train",report.train_matches.toLocaleString("en-US"));
      $("model-lab-body").replaceChildren(...Object.entries(models).sort(([,a],[,b])=>a.report.validation.log_loss-b.report.validation.log_loss).map(([key,m])=>{
        const r=m.report, t=decisive?r.decisive_test:r.test;
        const tr=row([m.label+(key===selection.recommended?" · recommended":""),r.validation.log_loss.toFixed(3),t.matches,`${(t.accuracy*100).toFixed(1)}%`,t.log_loss.toFixed(3),t.brier_score.toFixed(3)]);
        if(key===selection.recommended)tr.className="recommended";
        return tr;
      }));
    };
    $("model-lab-competition").addEventListener("change",render);$("model-lab-mode").addEventListener("change",render);render();
  }

  function initFixtures() {
    const client=window.FOOTBOT_SERVER;
    if (document.documentElement.dataset.inference!=="server" || !client?.fixtures) return;
    $("fixtures").hidden=false;$("fixtures-nav").hidden=false;
    setOptions("fixtures-competition",[["ucl","Champions League"],...Object.entries(data.domestic_history).map(([code,item])=>[code,item.label])]);
    let latest=null, pending=false, renderedKey=null, active=null, generation=0;
    const displayTime=s=>new Intl.DateTimeFormat("en-GB",{dateStyle:"medium",timeStyle:"short",timeZone:"UTC"}).format(new Date(s))+" UTC";
    function stateOf(group){
      const age=group.observed_at ? Date.now()-Date.parse(group.observed_at) : 0;
      return ["fresh","stale"].includes(group.state) && (age>=3600000 || age < -60000) ? "expired" : group.state==="fresh" && age>=900000 ? "stale" : group.state;
    }
    function cancel(){
      generation++;
      if(active){active.controller.abort();active.output.hidden=true;active.button.disabled=false;active=null;}
    }
    async function predictFixture(code,group,match,output,button){
      if(!latest || latest.competitions[code]!==group || stateOf(group)!=="fresh" || Date.parse(match.kickoff_utc)<=Date.now()) {render();return;}
      cancel();const id=generation, controller=new AbortController();
      active={controller,output,button};button.disabled=true;output.hidden=false;
      output.replaceChildren(node("p","Calculating archived-model probabilities…","muted"));
      const timeout=setTimeout(()=>controller.abort(),12000), mode=$("fixtures-mode").value;
      try{
        const model=code==="ucl"?data.prediction:data.domestic_predictions[code].model;
        const result=await client.fixturePrediction(code,match,group.observed_at,mode,model,controller.signal);
        if(id!==generation)return;
        if(controller.signal.aborted)throw new Error("Prediction timed out.");
        if(stateOf(group)!=="fresh" || Date.parse(match.kickoff_utc)<=Date.now()){render();return;}
        const shown=window.FOOTBOT_PREDICT.wholePercent(result.probabilities), decisive=mode==="decisive";
        const outcomes=node("div",undefined,`fixture-outcomes${decisive?" decisive":""}`);
        const labels=[match.home,"Draw",match.away];
        for(const i of decisive?[0,2]:[0,1,2]){
          const item=node("div",undefined,"fixture-probability"), meter=node("meter");
          meter.min=0;meter.max=100;meter.value=shown[i];meter.setAttribute("aria-label",`${labels[i]} probability`);
          item.append(node("span",labels[i]),node("strong",`${shown[i]}%`),meter);outcomes.append(item);
        }
        const link=match.archive_link, h=result.contexts[link.home], a=result.contexts[link.away];
        const gap=Date.now()-Date.parse(model.data_as_of+"T00:00:00Z"), days=Math.max(0,Math.floor(gap/86400000));
        const bin=result.reliability;
        output.replaceChildren(node("strong","Historical-model estimate"),outcomes,
          node("p",`Model snapshot: ${date(model.data_as_of)} (${days} days old). Club data last seen: ${date(h.last_seen)} / ${date(a.last_seen)}. Listed home venue assumed; no current form, injuries or lineup data.`,"fineprint"),
          node("p",decisive?`Conditional winner-only probabilities; original draw chance ${(100*result.standard[1]).toFixed(1)}%. Not extra time, penalties or qualification.`:"Three-way regulation-time probabilities; not a real-time forecast.","fineprint"),
          node("p",bin?.matches?`Historical probability band: ${bin.matches} held-out matches, ${(100*bin.accuracy).toFixed(1)}% observed accuracy.${bin.matches<30?" Small sample.":""}`:"No held-out matches in this probability band.","fineprint"));
      }catch(error){if(id===generation)output.replaceChildren(node("p",controller.signal.aborted?"Prediction timed out. Retry.":error.message||"Prediction unavailable.","notice"));}
      finally{clearTimeout(timeout);if(id===generation)button.disabled=false;}
    }
    function render() {
      if (!latest) return;
      const code=$("fixtures-competition").value, group=latest.competitions[code], state=stateOf(group);
      const matches=group.matches.filter(m=>Date.parse(m.kickoff_utc)>Date.now());
      const key=JSON.stringify([code,state,group.observed_at,$("fixtures-mode").value,matches.map(m=>m.id)]);
      if(key===renderedKey)return;renderedKey=key;cancel();$("fixtures-list").replaceChildren();
      const messages={disabled:"Upcoming fixture feed is not enabled on this deployment.",waiting:"Waiting for the first scheduled provider refresh.",unavailable:"The provider schedule is currently unavailable.",expired:"The last provider snapshot expired. Fixtures are hidden until a successful refresh.",fresh:"Cached schedule",stale:"Stale cached schedule — dates may have changed"};
      text("fixtures-status",`${messages[state]}${group.observed_at?` · Last fetched ${displayTime(group.observed_at)}`:""}${["fresh","stale"].includes(state)?` · ${matches.length} upcoming fixtures`:""}`);
      $("fixtures-source").hidden=!latest.enabled;
      text("fixtures-source",`${latest.attribution}. Next ${latest.window_days} UTC calendar days; refreshed approximately every ${latest.refresh_minutes} minutes. Kickoff times may change.`);
      if (!["fresh","stale"].includes(state)) return;
      if (!matches.length) $("fixtures-list").append(node("p","No confirmed upcoming club matchups in this snapshot.","muted"));
      for (const match of matches) {
        const card=node("div",undefined,"fixture-row"), when=match.status==="TIMED"?displayTime(match.kickoff_utc):`${date(match.kickoff_utc.slice(0,10))} · Time tentative`;
        card.append(node("small",when),node("strong",match.home),node("span","vs"),node("strong",match.away));
        const actions=node("div",undefined,"fixture-actions");
        if(match.archive_link && state==="fresh" && client.fixturePrediction){
          const button=node("button","Predict from archive");button.type="button";
          const output=node("div",undefined,"fixture-forecast");output.hidden=true;output.setAttribute("role","status");
          button.setAttribute("aria-label",`Predict ${match.home} vs ${match.away} using archived model`);
          button.addEventListener("click",()=>predictFixture(code,group,match,output,button));actions.append(button);
          actions.append(node("span",`Archive: ${date(match.archive_link.data_as_of)}`,"fineprint"));card.append(actions,output);
        }else{actions.append(node("span",state!=="fresh"?"Refresh schedule before predicting.":"No distinct archived club link; schedule only.","fineprint"));card.append(actions);}
        $("fixtures-list").append(card);
      }
    }
    async function refresh() {
      if(pending)return;pending=true;latest=null;renderedKey=null;cancel();$("fixtures-refresh").disabled=true;$("fixtures-list").replaceChildren();
      text("fixtures-status","Checking cached schedule…");const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),10000);
      try {latest=await client.fixtures(controller.signal);render();} catch (error) {text("fixtures-status",controller.signal.aborted?"Schedule request timed out. Retry.":error.message||"Schedule service unavailable. Check again later.");$("fixtures-source").hidden=true;}
      finally {clearTimeout(timeout);pending=false;$("fixtures-refresh").disabled=false;}
    }
    $("fixtures-competition").addEventListener("change",render);$("fixtures-mode").addEventListener("change",render);$("fixtures-refresh").addEventListener("click",refresh);refresh();
    // Age and hide old fixtures locally, without keeping Render awake or contacting the provider.
    setInterval(render,60000);
  }

  function initTeams() {
    const models={...data.domestic_predictions,ucl:{label:"Champions League",model:data.prediction}},client=window.FOOTBOT_SERVER;
    let pending=null,generation=0;
    setOptions("team-competition",Object.entries(models).map(([code,item])=>[code,item.label]));
    $("team-competition").value="en";
    function reset(){generation++;if(pending)pending.abort();pending=null;$("team-output").hidden=true;$("team-run").disabled=false;text("team-status","Choose clubs and load the archive.");}
    function clubs(){const names=Object.keys(models[$("team-competition").value].model.teams);for(const id of ["team-home","team-away"])setOptions(id,names.map(name=>[name,name]));$("team-away").value=names[1];reset();}
    function profile(name,info){const card=node("article",undefined,"team-insight"),form=node("div",undefined,"form-strip");for(const outcome of info.recent_form){const chip=node("span",outcome,`form-${outcome.toLowerCase()}`);chip.title={W:"Win",D:"Draw",L:"Loss"}[outcome];form.append(chip);}
      card.append(node("h3",name),node("p",`Last ${info.recent_matches} archived matches (oldest first)`,"fineprint"),form);
      for(const [label,value] of [["Elo rating",Math.round(info.elo)],["Smoothed points / game",info.points_per_game.toFixed(2)],["Smoothed goal difference / game",info.goal_difference.toFixed(2)],["Matches",info.games],["Last seen",date(info.last_seen)]]){const metric=node("div",undefined,"team-metric");metric.append(node("span",label),node("strong",value));card.append(metric);}return card;}
    async function load(){reset();const competition=$("team-competition").value,home=$("team-home").value,away=$("team-away").value,model=models[competition].model;
      if(home===away){text("team-status","Choose two different clubs.");return;}
      const id=generation,controller=new AbortController();pending=controller;$("team-run").disabled=true;text("team-status","Loading club intelligence.");const timeout=setTimeout(()=>controller.abort(),10000);
      try{const body=await client.teamIntelligence({competition,home,away},model,controller.signal);if(id!==generation)return;
        $("team-profiles").replaceChildren(profile(home,body.home_context),profile(away,body.away_context));
        const h=body.head_to_head;text("team-meetings",h.played?`${h.played} archived meetings · goals ${h.home_goals}-${h.away_goals} · last played ${date(h.last_seen)}`:"No recorded meetings in this competition archive.");
        $("team-h2h").replaceChildren(...[[`${home} wins`,h.home_wins],["Draws",h.draws],[`${away} wins`,h.away_wins]].map(([label,value])=>{const card=node("div");card.append(node("span",label),node("strong",value));return card;}));
        $("team-ratings").replaceChildren(...body.ratings.map((r,i)=>row([i+1,r.club,Math.round(r.elo),r.games,date(r.last_seen)],2)));
        text("team-scope",`Archived competition state through ${date(body.data_as_of)}. Ordered by unrounded Elo; ratings are not comparable across competitions.`);$("team-output").hidden=false;text("team-status","Archive verified.");
      }catch(err){if(id===generation)text("team-status",controller.signal.aborted?"Request timed out. Retry.":err.message||"Club intelligence unavailable.");}
      finally{clearTimeout(timeout);if(id===generation){pending=null;$("team-run").disabled=false;}}
    }
    $("team-competition").addEventListener("change",clubs);for(const id of ["team-home","team-away"])$(id).addEventListener("change",reset);$("team-run").addEventListener("click",load);clubs();
  }

  function initUcl() {
    text("count-seasons", data.seasons.length); text("count-matches", data.match_count.toLocaleString("en-US"));
    text("count-clubs", data.clubs.length); text("data-as-of", date(data.data_as_of));
    setOptions("season-select", data.seasons.map(item => [item.season,item.season.replace("-","–")]));
    $("season-select").disabled = false;
    $("title-leaders").replaceChildren(...data.titles.slice(0,5).map(item => {
      const entry = node("div",undefined,"leader-row"); entry.append(node("strong",item.club),node("span",item.titles)); return entry;
    }));
    $("champions-body").replaceChildren(...data.seasons.map(item => {
      const f = item.final, champion = item.summary.champion;
      return row([item.season,champion,f.home === champion ? f.away : f.home, `${f.home} ${score(f.final_score)} ${f.away}${f.penalties ? ` (${score(f.penalties)} pens)` : ""}`],1);
    }));
    for (const id of ["club-a","club-b"]) setOptions(id,data.clubs.map(club => [club,club]));
    $("club-a").value = data.clubs.includes("Real Madrid") ? "Real Madrid" : data.clubs[0];
    $("club-b").value = data.clubs.includes("Bayern München") ? "Bayern München" : data.clubs[1];
    $("season-select").addEventListener("change",renderSeason);
    $("standing-search").addEventListener("input",renderStandings);
    $("group-select").addEventListener("change",renderStandings);
    for (const [id,event] of [["stage-select","change"],["match-search","input"]]) $(id).addEventListener(event,() => {page=0;renderMatches();});
    $("prev-page").addEventListener("click",() => {page--;renderMatches();});
    $("next-page").addEventListener("click",() => {page++;renderMatches();});
    $("club-a").addEventListener("change",renderComparison); $("club-b").addEventListener("change",renderComparison);
    renderSeason(); renderComparison();
  }

  function init() {
    if (!workspace || workspace === "ucl") initUcl();
    if (!workspace || workspace === "league") initLeagues();
    if (!workspace || workspace === "models") { initPerformance(); initModelLab(); }
    if (!workspace || workspace === "fixtures") initFixtures();
    if (workspace === "teams") initTeams();
    if (!workspace || workspace === "predict") {
      try { initPrediction(); } catch { text("pred-error", "Prediction unavailable. Reload the verified bundle."); $("pred-error").hidden = false; }
    }
    $("load-status").hidden = true; $("dashboard").hidden = false;
    if(workspace && ["#results","#compare","#champions","#performance"].includes(window.location.hash)) $(window.location.hash.slice(1))?.scrollIntoView();
  }
  try { init(); } catch { text("load-status","Archive rendering failed. Rebuild or reload the static bundle."); }
})();
