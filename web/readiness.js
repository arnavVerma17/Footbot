"use strict";
const readinessUI={data:null,selection:null,busy:false};
const readinessLabels={token_missing:"Token required",sync_required:"Sync required",coverage_blocked:"Coverage blocked",waiting:"Coverage ready / waiting",ready:"Ready to record",unavailable:"Resources unavailable",missing:"Missing",complete:"Complete",incomplete:"Incomplete",stale:"Stale"};

function readinessBadge(status){
    const el=node("span",readinessLabels[status]||pretty(status),"pipeline-badge");
    if(["ready","waiting","complete"].includes(status))el.classList.add("pipeline-good");
    else if(["coverage_blocked","unavailable"].includes(status))el.classList.add("pipeline-bad");
    else el.classList.add("pipeline-warn");
    return el;
}

async function runReadiness(){
    if(readinessUI.busy)return;
    readinessUI.busy=true;$("readiness-refresh").disabled=true;
    set("readiness-message","Inspecting cached seasons and frozen model artifacts...");
    try{
        const d=await api(query("pipeline/readiness"),{timeoutMs:60000});
        readinessUI.data=d;renderReadiness(d);
    }catch(e){set("readiness-message","Audit failed: "+e.message+". Restart the server if this endpoint is unavailable.");}
    finally{readinessUI.busy=false;$("readiness-refresh").disabled=false;}
}

function renderReadiness(d){
    $("readiness-content").hidden=false;
    set("readiness-message","Local audit at "+pipelineTime(d.checked_at)+" UTC. "+(d.provider_configured?"A token is configured; its access has not been tested by this audit.":"Provider token is not configured.")+" No provider requests were made.");
    const summary=$("readiness-summary");summary.replaceChildren();
    liveMetric(summary,"Coverage ready",d.coverage_ready_count+" / "+d.competitions.length,"Rechecked against the local cache");
    liveMetric(summary,"Required seasons",String(d.competitions.reduce((n,c)=>n+c.required_seasons.length,0)),"From the frozen archive to the current season");
    liveMetric(summary,"Ready to record",String(d.competitions.filter(c=>c.state==="ready").length),"Token configured and eligible fixtures available");
    const host=$("readiness-leagues");host.replaceChildren();
    for(const c of d.competitions){
        const button=node("button",pretty(c.competition),"text-button pipeline-league-button");button.type="button";
        button.addEventListener("click",()=>{readinessUI.selection=c.competition;renderReadinessDetail();});
        const complete=c.required_seasons.filter(s=>s.status==="complete").length;
        row(host,[button,c.archive_through||"-",c.required_seasons.length?complete+" / "+c.required_seasons.length:"-",readinessBadge(c.state),c.progress.length?c.progress.map(p=>p.settled+"/"+p.target_settled).join(" · "):"-"]);
    }
    if(!d.competitions.some(c=>c.competition===readinessUI.selection))readinessUI.selection=d.competitions[0]?.competition;
    renderReadinessDetail();
}

function renderReadinessDetail(){
    const c=readinessUI.data?.competitions.find(x=>x.competition===readinessUI.selection);if(!c)return;
    set("readiness-detail-title",pretty(c.competition)+" · "+c.provider_code);
    set("readiness-action",c.next_action);
    const seasons=$("readiness-seasons"),issues=$("readiness-issues"),identities=$("readiness-identities"),progress=$("readiness-progress");
    for(const el of [seasons,issues,identities,progress])el.replaceChildren();
    if(!c.required_seasons.length)emptyRow(seasons,"No required seasons determined.",4);
    for(const s of c.required_seasons)row(seasons,[liveSeason(s.season),s.fixtures??"-",readinessBadge(s.status),Number.isFinite(s.age_hours)?num(s.age_hours,1):"-"]);
    if(!c.coverage_issues.length)issues.append(node("li",c.coverage_ready?"All coverage checks passed.":"Coverage could not be confirmed."));
    for(const issue of c.coverage_issues)issues.append(node("li",issue));
    if(!c.identity_review.length)emptyRow(identities,"No unresolved identities found in available snapshots.",3);
    for(const club of c.identity_review)row(identities,[club.provider_name+" / "+club.provider_id,club.completed_prior_day,club.other_fixtures]);
    if(!c.progress.length)progress.append(node("p","Current model unavailable.","section-caption"));
    for(const p of c.progress){
        const item=node("div",undefined,"readiness-progress-item");
        const label=node("div",undefined,"readiness-progress-label");
        label.append(node("strong",p.policy==="manual"?"Manual":"Scheduled · "+p.horizon_hours+" h"),node("span",p.settled+" / "+p.target_settled));
        const bar=document.createElement("progress");bar.max=p.target_settled;bar.value=Math.min(p.settled,p.target_settled);bar.setAttribute("aria-label",p.policy+" settled forecasts");
        item.append(label,bar,node("small",p.pending+" pending · "+p.excluded+" excluded · "+p.remaining+" more settled needed"));progress.append(item);
    }
    if(c.eligible_upcoming!==null)progress.append(node("p",c.eligible_upcoming+" eligible upcoming · "+c.eligible_capture_window+" in scheduled capture window.","section-caption"));
}

document.addEventListener("DOMContentLoaded",()=>{
    $("readiness-refresh").addEventListener("click",runReadiness);
    $("readiness-open-live").addEventListener("click",()=>{if(readinessUI.selection){$("live-competition").value=readinessUI.selection;openTab("tab-live");}});
});
