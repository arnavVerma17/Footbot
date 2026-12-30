"use strict";
const leagueStageState = {mode:"knockout",options:null,result:null,loading:false,busy:false};

function loadTournamentWorkspace(){
    if(leagueStageState.mode==="league")loadLeagueStage();
    else loadTournament();
}
function switchTournamentMode(mode){
    leagueStageState.mode=mode;
    $("tournament-knockout-view").hidden=mode!=="knockout";
    $("tournament-league-view").hidden=mode!=="league";
    for(const [id,value] of [["mode-knockout","knockout"],["mode-league","league"]])
        $(id).setAttribute("aria-pressed",String(mode===value));
    loadTournamentWorkspace();
}
function leagueStageControls(){
    const disabled=!leagueStageState.options||leagueStageState.busy;
    for(const id of ["league-stage-season","league-stage-trials","league-stage-seed","league-stage-run"])$(id).disabled=disabled;
}
function leagueStageScope(){
    const s=leagueStageState.options.seasons.find(x=>x.season===$("league-stage-season").value);
    set("league-stage-scope",leagueStageState.options.model+" · historical ratings through "+dateLabel(s.rating_cutoff)+" · archived schedule.");
}
function clearLeagueStage(){
    leagueStageState.result=null;
    $("league-stage-results").hidden=true;
    $("league-stage-export").disabled=true;
}
async function loadLeagueStage(){
    if(leagueStageState.options||leagueStageState.loading)return;
    leagueStageState.loading=true;
    set("league-stage-status","Loading archived schedules...");
    try{
        const options=await api(query("champions-league/league-stage/options"));
        leagueStageState.options=options;
        $("league-stage-season").replaceChildren(...options.seasons.map(s=>new Option(s.season.replace("-","/"),s.season)));
        $("league-stage-season").value=options.default_season;
        leagueStageScope();leagueStageControls();
        await runLeagueStage();
    }catch(e){set("league-stage-status","Unable to load schedules: "+e.message+" Select League stage to retry.");}
    finally{leagueStageState.loading=false;}
}
async function runLeagueStage(){
    if(!leagueStageState.options||leagueStageState.busy||!$("league-stage-form").reportValidity())return;
    const season=$("league-stage-season").value,trials=Number($("league-stage-trials").value),seed=Number($("league-stage-seed").value);
    clearLeagueStage();leagueStageState.busy=true;leagueStageControls();
    set("league-stage-status","Simulating "+trials.toLocaleString()+" complete league stages...");
    try{
        const r=await api(query("champions-league/league-stage"),{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({season,trials,seed})});
        leagueStageState.result=r;
        renderLeagueStage(r);
        set("league-stage-status",r.trials.toLocaleString()+" simulations completed · seed "+r.seed+".");
    }catch(e){set("league-stage-status","Simulation failed: "+e.message);}
    finally{leagueStageState.busy=false;leagueStageControls();}
}
function leagueMetric(label,value,note){
    const item=node("div",undefined,"league-metric");
    item.append(node("span",label),node("strong",value));
    if(note)item.append(node("small",note));
    return item;
}
function renderLeagueStage(r){
    const leader=r.clubs[0], top8=r.cutoffs.top8, top24=r.cutoffs.top24;
    $("league-stage-summary").replaceChildren(
        leagueMetric("Leading projected club",leader.club,"Average rank "+num(leader.expected_rank,1)),
        leagueMetric("8th-place points",top8.median,top8.p10+"–"+top8.p90+" (10th–90th percentile)"),
        leagueMetric("24th-place points",top24.median,top24.p10+"–"+top24.p90+" (10th–90th percentile)"),
        leagueMetric("Simulated fixtures",(r.trials*r.fixture_count).toLocaleString(),r.season.replace("-","/")+" archive")
    );
    $("league-stage-method").replaceChildren(...r.assumptions.map(s=>node("li",s)));
    set("league-stage-mc","Worst-case 95% sampling margin: ±"+num(r.worst_case_mc_margin_pp,2)+" percentage points. Excludes model uncertainty.");
    $("league-stage-search").value="";
    $("league-stage-sort").value="expected_rank";
    const clubs=r.clubs.map(c=>c.club).sort((a,b)=>a.localeCompare(b));
    $("league-stage-club").replaceChildren(...clubs.map(c=>new Option(c,c)));
    $("league-stage-club").value=clubs.includes("Real Madrid")?"Real Madrid":leader.club;
    renderLeagueStageTable();renderLeagueClub();
    const body=$("league-stage-sample");
    body.replaceChildren();
    const labels={direct:"Direct R16",playoff:"Playoffs",eliminated:"Eliminated"};
    for(const t of r.sample_table){
        const status=node("span",labels[t.zone],"league-zone league-zone-"+t.zone);
        row(body,[t.rank,t.club,t.wins,t.draws,t.losses,t.gf,t.ga,t.gd,t.points,status]);
    }
    $("league-stage-results").hidden=false;
    $("league-stage-export").disabled=false;
}
function renderLeagueStageTable(){
    const r=leagueStageState.result;if(!r)return;
    const key=$("league-stage-sort").value,search=$("league-stage-search").value.trim().toLowerCase();
    const clubs=r.clubs.filter(c=>c.club.toLowerCase().includes(search)).sort((a,b)=>(key==="expected_rank"?a[key]-b[key]:b[key]-a[key])||a.expected_rank-b.expected_rank||a.club.localeCompare(b.club));
    const body=$("league-stage-rows");body.replaceChildren();
    if(!clubs.length){emptyRow(body,"No matching clubs.",9);return;}
    for(const c of clubs){
        const name=node("button",c.club,"league-club-link");name.type="button";
        name.addEventListener("click",()=>{$("league-stage-club").value=c.club;renderLeagueClub();$("league-stage-club").scrollIntoView({block:"center",behavior:"smooth"});});
        const track=node("div",undefined,"league-qualification-track");
        track.setAttribute("aria-label","Direct "+pct(c.top8)+", playoff "+pct(c.playoff)+", eliminated "+pct(c.eliminated));
        for(const [prob,cls] of [[c.top8,"league-direct"],[c.playoff,"league-playoff"],[c.eliminated,"league-eliminated"]]){
            const part=node("span",undefined,cls);part.style.width=(prob*100)+"%";track.append(part);
        }
        row(body,[name,num(c.expected_rank,1),num(c.expected_points,1),track,pct(c.top8),pct(c.playoff),pct(c.eliminated),pct(c.top24),num(c.opponent_elo,0)]);
    }
}
function renderLeagueClub(){
    const r=leagueStageState.result;if(!r)return;
    const c=r.clubs.find(c=>c.club===$("league-stage-club").value);if(!c)return;
    $("league-stage-club-metrics").replaceChildren(
        leagueMetric("Preseason Elo",num(c.preseason_elo,0),c.prior_games?c.prior_games+" prior UCL matches":"No prior UCL history"),
        leagueMetric("Finish first",pct(c.first)),
        leagueMetric("Direct round of 16",pct(c.top8)),
        leagueMetric("Playoff entry",pct(c.playoff)),
        leagueMetric("Opponents' mean Elo",num(c.opponent_elo,0))
    );
    const chart=$("league-stage-histogram");chart.replaceChildren();
    const max=Math.max(...c.rank_distribution);
    c.rank_distribution.forEach((p,i)=>{
        const bar=node("div",undefined,"league-histogram-column");
        const fill=node("span",undefined,i<8?"league-direct":i<24?"league-playoff":"league-eliminated");
        fill.style.height=(100*p/max)+"%";
        bar.title="Rank "+(i+1)+": "+pct(p);bar.setAttribute("aria-label",bar.title);
        bar.append(fill);chart.append(bar);
    });
    const body=$("league-stage-fixtures");body.replaceChildren();
    for(const f of c.fixtures)row(body,[dateLabel(f.date),f.opponent,f.venue,pct(f.win),pct(f.draw),pct(f.loss),num(f.expected_points,2),f.sample_score.join("–")]);
}
function exportLeagueStage(){
    const r=leagueStageState.result;if(!r)return;
    const keys=["club","expected_rank","expected_points","expected_gd","first","top8","playoff","eliminated","top24","preseason_elo","prior_games","opponent_elo"];
    const lines=[["season","rating_cutoff","trials","seed",...keys],...r.clubs.map(c=>[r.season,r.rating_cutoff,r.trials,r.seed,...keys.map(k=>c[k])])];
    const csv=lines.map(l=>l.map(x=>'"'+String(x).replaceAll('"','""')+'"').join(",")).join("\r\n");
    const url=URL.createObjectURL(new Blob(["\ufeff"+csv],{type:"text/csv;charset=utf-8"}));
    const a=node("a");a.href=url;a.download="footbot_league_stage_"+r.season+"_seed_"+r.seed+".csv";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
document.addEventListener("DOMContentLoaded",()=>{
    $("mode-knockout").addEventListener("click",()=>switchTournamentMode("knockout"));
    $("mode-league").addEventListener("click",()=>switchTournamentMode("league"));
    $("league-stage-form").addEventListener("submit",e=>{e.preventDefault();runLeagueStage();});
    for(const id of ["league-stage-season","league-stage-trials","league-stage-seed"])
        $(id).addEventListener("change",()=>{clearLeagueStage();leagueStageScope();set("league-stage-status","Settings changed. Run a new simulation.");});
    $("league-stage-search").addEventListener("input",renderLeagueStageTable);
    $("league-stage-sort").addEventListener("change",renderLeagueStageTable);
    $("league-stage-club").addEventListener("change",renderLeagueClub);
    $("league-stage-export").addEventListener("click",exportLeagueStage);
});
