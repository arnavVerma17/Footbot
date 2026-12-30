"use strict";
let phase5Report = null, profileToken = 0;

function updateDrawControl(){
  const available=phase5Report?.model_id === $("model-select").value;
  $("draw-sensitive").disabled=!available || state.running;
  if(!available) $("draw-sensitive").checked=false;
  set("draw-help",available?"Optional rule; prioritizes draws at an accuracy cost.":"Available with the validation-selected model after Phase 5 evaluation.");
}
function renderDrawDecision(data){
  const area=$("draw-decision"); area.hidden=!data?.decision_policy;
  area.replaceChildren();
  if(data?.decision_policy){area.append(node("strong","Draw-sensitive decision: "+data.decision_policy.outcome),node("span","Original model probabilities and most likely outcome are unchanged."));}
}
function resetTeamProfile(){
  profileToken++;
  const existing=$("profile-team").value;
  populateTeams($("profile-team"),state.teams,state.teams.includes(existing)?existing:$("home-team-select").value);
  clearProfile();
  set("team-profile-status","Choose a team to see completed-match performance.");
  if(state.activeTab==="tab-team")loadTeamProfile();
}
function clearProfile(){
  for(const id of ["profile-summary","profile-form-strip","profile-splits","profile-output","profile-fixtures"])$(id).replaceChildren();
  set("team-profile-caption","Completed league matches only.");set("profile-season","Last season in the dataset");set("profile-coverage","");
}
const seasonLabel = s => s?.length===4?"20"+s.slice(0,2)+"/"+s.slice(2):s;
async function loadTeamProfile(){
  const team=$("profile-team").value, league=$("league-select").value, token=++profileToken;
  clearProfile();if(!team){set("team-profile-status","No teams available for this competition.");return;}
  set("team-profile-status","Loading team performance…");
  try{
    const d=await api(query("team-profile",{league,team,window:$("profile-window").value}));
    if(token!==profileToken)return;
    set("team-profile-caption",d.team+" · "+pretty(d.league));
    set("team-profile-status",(d.active_in_latest_season?"Latest recorded league season: "+seasonLabel(d.latest_league_season):"Not present in the latest recorded league season. Showing last available season: "+seasonLabel(d.team_season))+". Last played "+dateLabel(d.last_played)+"; dataset through "+dateLabel(d.data_as_of)+".");
    const summary=$("profile-summary"), r=d.recent, prev=d.previous;
    card(summary,"Historical Elo",num(d.elo,1));card(summary,"Latest-season Elo rank",d.elo_rank==null?"Not ranked":d.elo_rank+" / "+d.ranked_teams);
    card(summary,"Recent points",r.points+" / "+(r.matches*3));card(summary,"Recent win rate",pct(r.win_rate));
    for(const f of d.fixtures){const item=node("span",f.outcome,"form-result form-"+f.outcome.toLowerCase());item.title=f.opponent+" · "+f.goals_for+"-"+f.goals_against;item.setAttribute("aria-label",f.opponent+" "+f.outcome);$("profile-form-strip").append(item);}
    set("profile-season",seasonLabel(d.team_season)+" · recorded matches");
    for(const [label,m] of [["Overall",d.season],["Home",d.home],["Away",d.away]])row($("profile-splits"),[label,m.matches,[m.wins,m.draws,m.losses].join("-"),num(m.points_per_match,2),m.goals_for,m.goals_against,m.goal_difference]);
    const out=$("profile-output");card(out,"Points per match",num(r.points_per_match,2));card(out,"Previous window PPG",num(prev.points_per_match,2));card(out,"Goals per match",num(r.goals_for_per_match,2));card(out,"Conceded per match",num(r.goals_against_per_match,2));card(out,"Shots per match",num(d.recent_shots.shots.average,1));card(out,"Shots on target",num(d.recent_shots.shots_on_target.average,1));
    set("profile-coverage","Shot data covers "+d.recent_shots.shots.matches_with_data+" of "+r.matches+" recent fixtures; shots on target covers "+d.recent_shots.shots_on_target.matches_with_data+". Previous window: "+prev.matches+" matches.");
    for(const f of [...d.fixtures].reverse()){const result=node("span",f.outcome,"form-result compact form-"+f.outcome.toLowerCase());row($("profile-fixtures"),[dateLabel(f.date),f.opponent,f.venue,f.goals_for+" - "+f.goals_against,result,f.points]);}
  }catch(e){if(token===profileToken)set("team-profile-status",e.message);}
}
function renderPolicy(){
  if(!phase5Report)return;
  const key=$("policy-period").value, d=phase5Report.decisions[key];if(!d)return;
  const summary=$("policy-summary"), rows=$("policy-rows");summary.replaceChildren();rows.replaceChildren();
  card(summary,"Draw recall gain",((d.draw_sensitive.draw_recall-d.default.draw_recall)*100).toFixed(2)+" pp");
  card(summary,"Accuracy change",((d.draw_sensitive.accuracy-d.default.accuracy)*100).toFixed(2)+" pp");
  card(summary,"Draw multiplier",num(phase5Report.policy.multiplier,3)+"×");
  for(const [label,m] of [["Default argmax",d.default],["Draw-sensitive",d.draw_sensitive]])row(rows,[label,pct(m.accuracy),num(m.macro_f1,4),pct(m.draw_recall),pct(m.draw_precision),m.draw_predictions]);
  set("phase5-status",phase5Report.model+" · "+d.period.rows.toLocaleString()+" matches · "+dateLabel(d.period.start)+" – "+dateLabel(d.period.end));
  set("policy-note",(key==="historical_test"?"Retrospective test, not unseen-season evidence. ":key==="validation"?"Policy selected on these validation matches. ":"Frozen future-season evaluation. ")+"The validation accuracy-loss budget was 2 percentage points. The default probability model is unchanged.");
}
async function loadPhase5(){
  try{
    phase5Report=await api(query("phase5"));
    if(phase5Report.decisions.fresh_seasons)$("policy-period").add(new Option("Fresh seasons","fresh_seasons"));
    renderPolicy();updateDrawControl();
    if(phase5Report.fresh_evaluation){const d=phase5Report.fresh_evaluation;set("fresh-status",d.period.rows.toLocaleString()+" fresh matches scored using frozen models through "+dateLabel(d.period.end)+".");const comparison=(models)=>Object.entries(models).map(([n,m])=>[n,pct(m.accuracy),num(m.log_loss,5),num(m.brier_score,4),pct(m.outcomes.Draw.recall)]);reportTable($("fresh-results"),"Frozen model comparison",comparison(d.models));for(const [season,block] of Object.entries(d.by_season||{}))reportTable($("fresh-results"),season+" · "+block.period.rows.toLocaleString()+" matches",comparison(block.models));}
    else set("fresh-status","No imported 2025/26 or later matches. Fresh-season performance is unverified; the historical benchmark is not a substitute.");
  }catch(e){set("phase5-status",e.message);set("fresh-status","Phase 5 report unavailable. Run the Phase 5 pipeline.");}
}
document.addEventListener("DOMContentLoaded",()=>{
  $("team-profile-form").addEventListener("submit",e=>{e.preventDefault();loadTeamProfile();});
  $("profile-team").addEventListener("change",loadTeamProfile);
  $("profile-window").addEventListener("change",loadTeamProfile);
  $("policy-period").addEventListener("change",renderPolicy);
  $("draw-sensitive").addEventListener("change",()=>{renderDrawDecision(null);clearForecast();});
});
