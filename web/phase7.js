"use strict";
const fixtureState={data:null,busy:false,sequence:0};
const sourceName=s=>s==="football-data.org"?"Football-data.org":"Manual CSV";
const utcLabel=value=>value?new Date(value).toISOString().slice(0,16).replace("T"," "):"—";
function fixtureBusy(busy){
  fixtureState.busy=busy;
  $("fixture-sync").disabled=busy||!fixtureState.data?.provider_configured;
  $("fixture-import").disabled=busy;
  $("fixture-refresh").disabled=busy;
  document.querySelectorAll(".fixture-forecast-button").forEach(b=>b.disabled=busy);
}
async function loadFixtures(){
  const seq=++fixtureState.sequence;
  try{
    const data=await api(query("fixtures"));
    if(seq!==fixtureState.sequence)return;
    fixtureState.data=data;
    set("provider-state",data.provider_configured?"API token configured · sync to request current fixtures.":"Not configured · import a CSV or configure the API token.");
    const age=Math.floor((new Date(data.now_utc)-new Date(data.data_as_of+"T00:00:00Z"))/86400000);
    set("fixture-data-note","Model history through "+dateLabel(data.data_as_of)+". "+(age>data.freshness_policy.league_days?"Stale history: prospective forecasts are blocked until recent completed match data is imported.":"Forecasts also require league and team-level freshness.")+" Fixture imports alone do not update the training history.");
    renderFixtureSchedule();renderLedger();renderSyncLog();
    fixtureBusy(fixtureState.busy);
  }catch(error){
    if(seq!==fixtureState.sequence)return;
    set("fixture-action-status","Fixture data unavailable: "+error.message);
    emptyRow($("fixture-rows"),"Could not load the fixture schedule. Restart the updated backend and refresh.",5);
  }
}
function fixtureMatch(f){
  const cell=node("div",undefined,"fixture-match");
  cell.append(node("strong",f.home_team+" vs "+f.away_team),node("small",pretty(f.league)));
  return cell;
}
function renderFixtureSchedule(){
  if(!fixtureState.data)return;
  const {fixtures,now_utc}=fixtureState.data,mode=$("fixture-period").value,league=$("fixture-league").value;
  const subset=fixtures.filter(f=>(league==="all"||f.league===league)&&(mode==="all"||(mode==="finished"?f.status==="FINISHED":new Date(f.kickoff_utc)>new Date(now_utc)&&["SCHEDULED","TIMED"].includes(f.status))));
  set("fixture-schedule-caption",subset.length+" shown · "+fixtures.length+" imported · UTC");
  const tbody=$("fixture-rows");tbody.replaceChildren();
  if(!subset.length){emptyRow(tbody,fixtures.length?"No fixtures match the selected filters.":"No imported fixtures. Sync a configured provider or import a real fixture CSV.",5);return;}
  for(const f of subset){
    const action=node("div",undefined,"fixture-action");
    if(f.eligible){
      const button=node("button","Record forecast","text-button fixture-forecast-button");button.type="button";
      button.addEventListener("click",()=>recordForecast(f));button.disabled=fixtureState.busy;action.append(button);
    }else{
      action.append(node("span",f.recorded?"Recorded":f.reason,f.recorded?"fixture-recorded":"muted-text fixture-reason"));
    }
    const status=f.status==="FINISHED"?f.home_goals+" – "+f.away_goals:pretty(f.status.toLowerCase());
    row(tbody,[utcLabel(f.kickoff_utc),fixtureMatch(f),sourceName(f.source),status,action]);
  }
}
function renderLedger(){
  if(!fixtureState.data)return;
  const source=$("ledger-source").value,ledger=fixtureState.data.ledger,summary=ledger.summary_by_source[source],area=$("ledger-metrics");
  area.replaceChildren();
  for(const [label,value] of [["Recorded",summary.recorded],["Settled",summary.settled],["Pending",summary.pending],["Excluded",summary.excluded],["Accuracy",pct(summary.accuracy)],["Log loss",num(summary.log_loss,5)],["Brier score",num(summary.brier_score,5)]])card(area,label,String(value));
  const entries=ledger.entries.filter(e=>e.fixture.source===source);
  set("ledger-note",summary.settled?summary.settled+" scored pre-kickoff forecasts. "+(summary.settled<100?"Small sample; treat metrics as descriptive.":"Performance is based on the selected source."):"No settled pre-kickoff forecasts for this source. Metrics remain blank until real results are imported.");
  const tbody=$("ledger-rows");tbody.replaceChildren();
  if(!entries.length){emptyRow(tbody,"No prediction records for this source yet.",5);return;}
  for(const e of entries){
    const p=e.forecast.probabilities,f=e.current_fixture;
    const audit=node("details",undefined,"fixture-audit");audit.append(node("summary","Details"));
    audit.append(node("p","Model: "+modelLabel(e.forecast.model)),node("p","Data through: "+e.forecast.data_as_of),node("p","Original kickoff: "+utcLabel(e.fixture.kickoff_utc)),node("p","Model SHA-256: "+e.fingerprints.model_sha256),node("p","Data SHA-256: "+e.fingerprints.data_sha256),node("p","Record SHA-256: "+e.record_sha256));
    if(e.settlement_reason)audit.append(node("p","Settlement: "+e.settlement_reason));
    const result=e.settlement==="settled"?f.home_goals+" – "+f.away_goals+" · "+(e.correct?"Correct":"Incorrect"):pretty(e.settlement);
    row(tbody,[utcLabel(e.created_at),fixtureMatch(e.fixture),[p.home_win,p.draw,p.away_win].map(v=>pct(v)).join(" / "),result,audit]);
  }
}
function renderSyncLog(){
  const tbody=$("fixture-sync-log");tbody.replaceChildren();
  const runs=fixtureState.data.ledger.recent_syncs;
  if(!runs.length){emptyRow(tbody,"No fixture imports or syncs yet.",4);return;}
  for(const r of runs)row(tbody,[utcLabel(r.observed_at),sourceName(r.source),r.count,r.changed]);
}
async function fixtureWrite(path,body){
  if(fixtureState.busy)return;
  fixtureBusy(true);set("fixture-action-status","Working…");
  try{
    const result=await api(query(path),{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    if(path.endsWith("/predict")){
      $("ledger-source").value=result.fixture.source;
      set("fixture-action-status","Forecast recorded at "+utcLabel(result.created_at)+" UTC. It cannot be replaced.");
    }else{
      set("fixture-action-status",result.received+" fixtures received; "+result.changed+" new or changed. Results remain separate from model history.");
      if(result.source==="manual_csv")$("ledger-source").value="manual_csv";
    }
    await loadFixtures();
  }catch(error){set("fixture-action-status",error.message);}
  finally{fixtureBusy(false);}
}
function recordForecast(fixture){fixtureWrite("fixtures/predict",{source:fixture.source,fixture_id:fixture.fixture_id});}
document.addEventListener("DOMContentLoaded",()=>{
  $("fixture-refresh").addEventListener("click",loadFixtures);
  $("fixture-sync").addEventListener("click",()=>fixtureWrite("fixtures/sync",{}));
  $("fixture-import").addEventListener("click",async()=>{
    const file=$("fixture-file").files[0];
    if(!file){set("fixture-action-status","Choose a fixture CSV first.");return;}
    if(!/\.csv$/i.test(file.name)){set("fixture-action-status","Choose a .csv text file.");return;}
    if(file.size>2000000){set("fixture-action-status","CSV must be 2 MB or smaller.");return;}
    try{const text=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());await fixtureWrite("fixtures/import",{csv:text});}catch(error){set("fixture-action-status","Choose a valid UTF-8 CSV file.");}
  });
  $("fixture-league").addEventListener("change",renderFixtureSchedule);
  $("fixture-period").addEventListener("change",renderFixtureSchedule);
  $("ledger-source").addEventListener("change",renderLedger);
  fixtureBusy(false);
});
