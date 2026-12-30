"use strict";
const liveState={data:null,busy:false,seq:0,timer:null};
const liveUtc=v=>v?new Date(v).toISOString().slice(0,16).replace("T"," "):"—";
const liveSeason=y=>y+"/"+String(y+1).slice(-2);
function liveControls(){
    const d=liveState.data;
    $("live-competition").disabled=liveState.busy;
    $("live-refresh").disabled=liveState.busy;
    $("live-sync").disabled=liveState.busy||!d?.provider_configured;
    $("live-auto").disabled=!d?.provider_configured;
    if(!d?.provider_configured)$("live-auto").checked=false;
    document.querySelectorAll(".live-predict-button").forEach(b=>b.disabled=liveState.busy);
}
async function loadLive(keepStatus=false){
    const seq=++liveState.seq,competition=$("live-competition").value;
    if(!keepStatus)set("live-status","Checking season coverage...");
    try{
        const data=await api(query("live",{competition}));
        if(seq!==liveState.seq)return;
        liveState.data=data;
        renderLive(data);
        if(!keepStatus)set("live-status",data.ready?"Coverage checks passed. Eligible fixtures can be forecast.":"Forecasts locked until required season coverage is complete.");
    }catch(e){if(seq===liveState.seq){liveState.data=null;set("live-status","Could not load live center: "+e.message);}}
    finally{if(seq===liveState.seq)liveControls();}
}
function liveMetric(host,label,value,detail){
    const item=node("div",undefined,"live-metric");item.append(node("span",label),node("strong",value));
    if(detail)item.append(node("small",detail));host.append(item);
}
function renderLive(d){
    set("live-ready",d.ready?"Coverage ready":"Coverage incomplete");
    $("live-ready").classList.toggle("live-ok",d.ready);
    set("live-token",d.provider_configured?"Provider connected":"API token not configured");
    const host=$("live-overview");host.replaceChildren();
    liveMetric(host,"Ratings through",dateLabel(d.rating_through),d.ratings_updated?"Verified provider replay":"Historical archive only");
    liveMetric(host,"Completed results",d.imported_completed.toLocaleString(),"Mapped post-archive matches");
    liveMetric(host,"Seasons synced",d.snapshots.length+" / "+d.required_seasons.length,"Required coverage");
    liveMetric(host,"Latest sync",d.snapshots.length?liveUtc(d.snapshots.reduce((a,b)=>a>b.observed_at?a:b.observed_at,"")):"Not synced","UTC");
    const coverage=$("live-coverage");coverage.replaceChildren();
    for(const y of d.required_seasons){
        const s=d.snapshots.find(s=>s.season===y),item=node("div",undefined,"live-season-card");
        const status=node("span",s?(s.complete_schedule?"Schedule complete":"Incomplete schedule"):"Missing","live-season-status"+(s?.complete_schedule?" live-ok":""));
        item.append(node("strong",liveSeason(y)),status,node("small",s?s.fixtures+" fixtures · "+liveUtc(s.observed_at)+" UTC":"Synchronize this season to close coverage gap"));
        coverage.append(item);
    }
    if(!d.required_seasons.length)coverage.append(node("p","No post-archive season currently required.","section-caption"));
    const issues=$("live-issues");issues.replaceChildren();
    if(!d.coverage_issues.length)issues.append(node("li","All season coverage checks passed."));
    else for(const x of d.coverage_issues)issues.append(node("li",x));
    if(d.issue_count>d.coverage_issues.length)issues.append(node("li","...and "+(d.issue_count-d.coverage_issues.length)+" more coverage issues."));
    set("live-mapping",d.unmapped_clubs.length?"Unmapped completed-match clubs: "+d.unmapped_clubs.join(", ")+". Resolve identities before forecasts.":"");
    const up=$("live-upcoming");up.replaceChildren();
    if(!d.upcoming.length)emptyRow(up,"No upcoming provider fixtures in cache.",5);
    for(const f of d.upcoming){
        let action=node("span",f.reason||"—","section-caption");
        if(f.eligible){action=node("button","Record forecast","text-button live-predict-button");action.type="button";action.addEventListener("click",()=>liveWrite("live/predict",{competition:d.competition,fixture_id:f.id}));}
        row(up,[liveUtc(f.kickoff_utc),f.home+" vs "+f.away,pretty(f.stage),pretty(f.status),action]);
    }
    const results=$("live-results");results.replaceChildren();
    if(!d.recent_results.length)emptyRow(results,"No completed provider results available.",3);
    for(const f of d.recent_results)row(results,[liveUtc(f.kickoff_utc).slice(0,10),f.home+" vs "+f.away,f.home_goals===null?"90-min score unavailable":f.home_goals+"–"+f.away_goals]);
    const ratings=$("live-ratings");ratings.replaceChildren();
    set("live-rating-caption",(d.ratings_updated?"Provider-updated ratings through ":"Historical ratings through ")+dateLabel(d.rating_through)+".");
    if(!d.rankings.length)emptyRow(ratings,"No club ratings.",3);
    for(const t of d.rankings)row(ratings,[t.club,num(t.elo,1),dateLabel(t.last_played)]);
    set("live-model-caption",d.model+" · separate score-only, pre-kickoff ledger.");
    const m=d.ledger.summary,metrics=$("live-metrics");metrics.replaceChildren();
    for(const [label,value] of [["Recorded",m.recorded],["Settled",m.settled],["Pending",m.pending],["Excluded",m.excluded],["Accuracy",pct(m.accuracy)],["Log loss",num(m.log_loss,4)],["Brier score",num(m.brier_score,4)]])card(metrics,label,String(value));
    set("live-benchmark","Historical holdout: "+pct(d.benchmark.test.accuracy)+" accuracy · "+num(d.benchmark.test.log_loss,4)+" log loss · "+d.benchmark.test.matches.toLocaleString()+" matches. Not live performance.");
    $("live-export").href=query("live/ledger/export",{competition:d.competition});
    const ledger=$("live-ledger");ledger.replaceChildren();
    if(!d.ledger.entries.length)emptyRow(ledger,"No prospective forecasts recorded for this competition.",4);
    for(const e of d.ledger.entries){
        const p=e.forecast.probabilities,f=e.current_fixture;
        const result=e.settlement==="settled"?f.home_goals+"–"+f.away_goals+" · "+(e.correct?"Correct":"Incorrect"):pretty(e.settlement);
        row(ledger,[liveUtc(e.created_at),e.fixture.home+" vs "+e.fixture.away,[p.home_win,p.draw,p.away_win].map(pct).join(" / "),result]);
    }
}
async function liveWrite(path,body){
    if(liveState.busy)return;liveState.busy=true;liveControls();
    set("live-status",path.endsWith("sync")?"Requesting full season schedules. Existing cache stays intact if a request fails.":"Recording pre-kickoff probabilities...");
    try{
        const r=await api(query(path),{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
        set("live-status",path.endsWith("sync")?r.fixtures+" fixtures synchronized across "+r.seasons.length+" seasons. Inspect coverage checks below.":"Forecast recorded at "+liveUtc(r.created_at)+" UTC. The original record cannot be overwritten.");
        await loadLive(true);
    }catch(e){set("live-status",e.message);}
    finally{liveState.busy=false;liveControls();}
}
function setLiveAuto(){
    if(liveState.timer){clearInterval(liveState.timer);liveState.timer=null;}
    if($("live-auto").checked){
        liveState.timer=setInterval(()=>{
            if(state.activeTab==="tab-live"&&!document.hidden&&!liveState.busy&&liveState.data?.provider_configured)
                liveWrite("live/sync",{competition:$("live-competition").value});
        },30*60*1000);
    }
}
document.addEventListener("DOMContentLoaded",()=>{
    $("live-competition").addEventListener("change",()=>{liveState.data=null;liveControls();loadLive();});
    $("live-refresh").addEventListener("click",()=>loadLive());
    $("live-sync").addEventListener("click",()=>liveWrite("live/sync",{competition:$("live-competition").value}));
    $("live-auto").addEventListener("change",setLiveAuto);
    liveControls();
});
