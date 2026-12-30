"use strict";
const tacticalState={options:null,result:null,loading:false,busy:false,scenario:"baseline"};
const tacticalFields=["tactical-competition","tactical-home","tactical-away","tactical-neutral","tactical-run"];
function tacticalControls(){
    for(const id of tacticalFields)$(id).disabled=!tacticalState.options||tacticalState.busy;
}
function resetTactical(){
    tacticalState.result=null;
    $("tactical-results").hidden=true;
    set("tactical-status","Choose a matchup, then analyze.");
}
function tacticalCompetition(){
    return tacticalState.options.competitions.find(c=>c.id===$("tactical-competition").value);
}
function updateTacticalTeams(preferredHome,preferredAway){
    const c=tacticalCompetition(), names=c.clubs.map(x=>x.name);
    const active=c.clubs.filter(x=>x.latest_season).map(x=>x.name);
    const prior=c.clubs.filter(x=>!x.latest_season).map(x=>x.name);
    for(const id of ["tactical-home","tactical-away"]){
        const select=$(id);select.replaceChildren();
        for(const [label,group] of [["Latest archived season",active],["Earlier archive",prior]]){
            if(!group.length)continue;
            const optgroup=node("optgroup");optgroup.label=label;
            optgroup.append(...group.map(name=>new Option(name,name)));select.append(optgroup);
        }
    }
    $("tactical-home").value=names.includes(preferredHome)?preferredHome:active[0]||names[0];
    $("tactical-away").value=names.includes(preferredAway)&&preferredAway!==$("tactical-home").value?preferredAway:(active.find(n=>n!==$("tactical-home").value)||names.find(n=>n!==$("tactical-home").value));
    $("tactical-neutral-label").hidden=c.id!=="Champions_League";
    $("tactical-neutral").checked=false;
    set("tactical-scope","Archive through "+dateLabel(c.data_as_of));
    resetTactical();
}
async function loadTactical(){
    if(tacticalState.options||tacticalState.loading)return;
    tacticalState.loading=true;set("tactical-status","Loading competitions and clubs...");
    try{
        tacticalState.options=await api(query("tactical/options"));
        const comps=tacticalState.options.competitions;
        $("tactical-competition").replaceChildren(...comps.map(c=>new Option(c.label,c.id)));
        const fixture=state.selectionReady?pair():{league:"La_Liga",home_team:"Real Madrid",away_team:"Barcelona"};
        $("tactical-competition").value=comps.some(c=>c.id===fixture.league)?fixture.league:comps[0].id;
        updateTacticalTeams(fixture.home_team,fixture.away_team);tacticalControls();
        await runTactical();
    }catch(e){set("tactical-status","Could not load analysis: "+e.message+". Select Tactical analysis again to retry.");}
    finally{tacticalState.loading=false;}
}
async function runTactical(){
    if(tacticalState.busy||!tacticalState.options)return;
    const competition=$("tactical-competition").value,home=$("tactical-home").value,away=$("tactical-away").value;
    if(!home||home===away){resetTactical();set("tactical-status","Choose two different clubs.");return;}
    resetTactical();tacticalState.busy=true;tacticalControls();set("tactical-status","Estimating team strength and score probabilities...");
    try{
        const result=await api(query("tactical/analyze"),{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({competition,home,away,neutral:competition==="Champions_League"&&$("tactical-neutral").checked})});
        tacticalState.result=result;tacticalState.scenario="baseline";
        renderTactical(result);
        set("tactical-status","Analysis complete · "+dateLabel(result.data_as_of)+" archive.");
    }catch(e){set("tactical-status","Analysis failed: "+e.message);}
    finally{tacticalState.busy=false;tacticalControls();}
}
function tacticalForm(id,values){
    $(id).replaceChildren(...values.map(v=>node("span",v,"form-result form-"+v.toLowerCase())));
}
function renderTactical(r){
    set("tactical-home-name",r.home.name);set("tactical-away-name",r.away.name);
    set("tactical-model",r.model+" · Historical input through "+dateLabel(r.model_data_as_of));
    set("tactical-venue",r.neutral?"Neutral venue":"Home / away");
    tacticalForm("tactical-home-form",r.home.form);tacticalForm("tactical-away-form",r.away.form);
    set("tactical-explanation",r.explanation.text);
    set("tactical-strength-note",r.strength_note);
    set("tactical-method",r.method);
    const compare=$("tactical-strengths");compare.replaceChildren();
    const fields=[["Attack strength","attack_index",2],["Defence strength","defence_index",2],["Elo rating","elo",0],["Goals scored / match","gf_per_match",2],["Goals conceded / match","ga_per_match",2],["Points / match","points_per_match",2]];
    if(r.mode==="historical_domestic")fields.push(["Venue goals scored","venue_gf",2],["Venue goals conceded","venue_ga",2]);
    for(const [label,key,decimals] of fields){
        const line=node("div",undefined,"tactical-metric-row"),left=node("div",undefined,"tactical-comparison-side"),right=node("div",undefined,"tactical-comparison-side tactical-comparison-away");
        const h=r.home[key],a=r.away[key],max=Math.max(h,a,.01);
        for(const [box,value] of [[left,h],[right,a]]){const track=node("div",undefined,"tactical-comparison-track"),bar=node("span");bar.style.width=(100*value/max)+"%";track.append(bar);box.append(node("strong",num(value,decimals)),track);}
        line.append(left,node("span",label,"tactical-metric-label"),right);compare.append(line);
    }
    const meta=$("tactical-team-meta");meta.replaceChildren();
    for(const t of [r.home,r.away]){
        const box=node("div",undefined,"tactical-meta-card");
        box.append(node("strong",t.name),node("span",t.recent_matches+" recent matches · last "+dateLabel(t.last_played)));
        if(!t.latest_season)box.append(node("span","Not in latest archived season","tactical-stale"));
        if(t.shots.shots&&t.shots.shots_on_target){
            for(const [label,key] of [["Shots","shots"],["Shots on target","shots_on_target"]]){
                const s=t.shots[key];box.append(node("span",label+": "+(s.average===null?"Unavailable":num(s.average,1)+" / match")+" ("+s.matches+" matches with data)"));
            }
        }
        meta.append(box);
    }
    const factors=$("tactical-factors");factors.replaceChildren();
    if(r.factors.length){
        factors.append(node("h3","Scoring-rate drivers"));
        for(const f of r.factors){
            const item=node("div",undefined,"tactical-factor");
            item.append(node("strong",f.team),node("span",num(f.league_rate,2)+" league rate × "+num(f.attack_multiplier,2)+" attack × "+num(f.opponent_concession_multiplier,2)+" opponent concessions"),node("b",num(f.rate,2)+" goals"));
            factors.append(item);
        }
        factors.append(node("p","Rate inputs are clipped to 0.15–5.5 before score estimation.","section-caption"));
    }
    $("tactical-scenario").replaceChildren(...r.scenarios.map(s=>new Option(s.label,s.id)));
    $("tactical-scenario").value="baseline";
    $("tactical-scenario-label").hidden=r.scenarios.length<=1;
    const base=r.scenarios[0],outcomes=$("tactical-outcomes");outcomes.replaceChildren();
    for(const [label,prob,cls] of [["Home win",r.outcome_probabilities.home_win,"tactical-home-prob"],["Draw",r.outcome_probabilities.draw,"tactical-draw-prob"],["Away win",r.outcome_probabilities.away_win,"tactical-away-prob"]]){
        const box=node("div",undefined,"tactical-outcome "+cls);box.append(node("span",label),node("strong",pct(prob)),progress(prob*100));outcomes.append(box);
    }
    set("tactical-home-eg",num(base.mean_home_goals,2));set("tactical-away-eg",num(base.mean_away_goals,2));
    set("tactical-score",base.top_scores[0].score.replace("-"," : "));set("tactical-score-prob",pct(base.top_scores[0].probability));
    renderTacticalScenario();$("tactical-results").hidden=false;
}
function renderTacticalScenario(){
    const r=tacticalState.result;if(!r)return;
    const s=r.scenarios.find(s=>s.id===$("tactical-scenario").value)||r.scenarios[0];
    tacticalState.scenario=s.id;
    set("tactical-grid-caption",r.score_model+" · home goals ↓ / away goals →");
    const base=r.scenarios[0];
    const pp=(v)=>((v>=0?"+":"")+num(100*v,1)+" pp");
    set("tactical-scenario-note",r.scenarios.length>1?"Scoring-rate inputs "+num(s.goal_inputs[0],2)+" : "+num(s.goal_inputs[1],2)+". "+(s.id==="baseline"?"Baseline statistical goal model.":"Home-win change "+pp(s.probabilities.home_win-base.probabilities.home_win)+"; away-win change "+pp(s.probabilities.away_win-base.probabilities.away_win)+". ML forecast remains fixed."):"UCL score distribution preserves the selected outcome model.");
    const table=$("tactical-grid");table.replaceChildren();
    const header=node("thead"),hr=node("tr");hr.append(node("th","H / A"));
    for(let a=0;a<s.matrix[0].length;a++){const th=node("th",String(a));th.scope="col";hr.append(th);}
    header.append(hr);table.append(header);
    const body=node("tbody"),max=Math.max(...s.matrix.flat());
    let chosen=null;
    for(const [h,values] of s.matrix.entries()){
        const tr=node("tr"),th=node("th",String(h));th.scope="row";tr.append(th);
        for(const [a,p] of values.entries()){
            const td=node("td"),button=node("button",p===0?"0":(p*100).toFixed(1),"tactical-cell");
            button.type="button";button.title=h+"–"+a+": "+pct(p);button.setAttribute("aria-label",button.title);
            button.style.backgroundColor="rgba(160,207,153,"+(0.045+.78*p/max)+")";
            if(p/max>.5)button.style.color="#101b12";
            button.addEventListener("click",()=>{
                for(const b of table.querySelectorAll(".tactical-cell.selected")){b.classList.remove("selected");b.setAttribute("aria-pressed","false");}
                button.classList.add("selected");button.setAttribute("aria-pressed","true");
                set("tactical-cell-detail",r.home.name+" "+h+"–"+a+" "+r.away.name+" · "+pct(p)+" · "+(h>a?"Home win":h===a?"Draw":"Away win"));
            });
            button.setAttribute("aria-pressed","false");td.append(button);tr.append(td);
            if(h+"-"+a===s.top_scores[0].score)chosen=button;
        }
        body.append(tr);
    }
    table.append(body);if(chosen)chosen.click();
    set("tactical-goals-caption",s.label+" · statistical score distribution, not the separate ML forecast.");
    const stats=$("tactical-indicators");stats.replaceChildren();
    for(const [label,val] of [["Home win",pct(s.probabilities.home_win)],["Draw",pct(s.probabilities.draw)],["Away win",pct(s.probabilities.away_win)],["Both teams score",pct(s.both_score)],["3+ total goals",pct(s.three_plus)],["Home clean sheet",pct(s.home_clean_sheet)],["Away clean sheet",pct(s.away_clean_sheet)],["Expected total goals",num(s.mean_home_goals+s.mean_away_goals,2)]])card(stats,label,val);
    const scores=$("tactical-top-scores");scores.replaceChildren();
    for(const t of s.top_scores){const item=node("div",undefined,"tactical-top-score");item.append(node("strong",t.score.replace("-"," : ")),progress(t.probability*100),node("span",pct(t.probability)));scores.append(item);}
}
function exportTactical(){
    const r=tacticalState.result;if(!r)return;
    const s=r.scenarios.find(x=>x.id===tacticalState.scenario);
    const lines=[["competition","data_as_of","home","away","neutral","scenario","home_goals","away_goals","probability"]];
    s.matrix.forEach((values,h)=>values.forEach((p,a)=>lines.push([r.competition,r.data_as_of,r.home.name,r.away.name,r.neutral,s.id,h,a,p])));
    const csv=lines.map(line=>line.map(x=>'"'+String(x).replaceAll('"','""')+'"').join(",")).join("\r\n");
    const url=URL.createObjectURL(new Blob(["\ufeff"+csv],{type:"text/csv;charset=utf-8"})),a=node("a");a.href=url;a.download="footbot_tactical_"+r.competition+"_"+s.id+".csv";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
document.addEventListener("DOMContentLoaded",()=>{
    $("tactical-form").addEventListener("submit",e=>{e.preventDefault();runTactical();});
    $("tactical-competition").addEventListener("change",()=>updateTacticalTeams());
    for(const id of ["tactical-home","tactical-away","tactical-neutral"])$(id).addEventListener("change",resetTactical);
    $("tactical-scenario").addEventListener("change",renderTacticalScenario);
    $("tactical-export").addEventListener("click",exportTactical);
});
