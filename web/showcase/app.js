"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const data = window.FOOTBOT_ARCHIVE;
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
  if (!data || data.schema !== 1 || !data.seasons.length) {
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

  function init() {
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
    $("load-status").hidden = true; $("dashboard").hidden = false;
  }
  try { init(); } catch { text("load-status","Archive rendering failed. Rebuild or reload the static bundle."); }
})();
