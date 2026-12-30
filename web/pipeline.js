"use strict";
const pipelineUI={data:null,busy:false,selected:null};
const pipelineTime=value=>value?new Date(value).toISOString().slice(0,16).replace("T"," "):"-";
const pipelineLabels={never_synced:"Not synchronized",stale:"Stale snapshot",ready_at_last_check:"Ready at last check",coverage_blocked:"Coverage blocked",unverified:"Unverified snapshot",sync_failed:"Sync failed",unavailable:"Unavailable",success:"Success",degraded:"Needs review",failed:"Failed",running:"Running",interrupted:"Interrupted"};

function pipelineBadge(status){
    const label=pipelineLabels[status]||pretty(status);
    const el=node("span",label,"pipeline-badge");
    if(["success","ready_at_last_check"].includes(status))el.classList.add("pipeline-good");
    else if(["failed","sync_failed","unavailable","interrupted"].includes(status))el.classList.add("pipeline-bad");
    else if(["running","degraded","coverage_blocked","stale"].includes(status))el.classList.add("pipeline-warn");
    return el;
}

function pipelineNext(comp,d){
    if(!comp.scheduled)return "Manual only";
    if(!d.provider_configured)return "Token required";
    if(!d.worker_running)return "Worker stopped";
    if(comp.last_run?.status==="running")return "In progress";
    const next=comp.last_run?.next_due_at;
    const due=d.provider_backoff_until&&(!next||d.provider_backoff_until>next)?d.provider_backoff_until:next;
    return due&&due>d.now_utc?pipelineTime(due):"Queued / due";
}

async function loadPipeline(){
    if(pipelineUI.busy)return;
    pipelineUI.busy=true;$("pipeline-refresh").disabled=true;
    if(!pipelineUI.data)set("pipeline-message","Checking persisted pipeline state...");
    try{
        const d=await api(query("pipeline"));pipelineUI.data=d;renderPipeline(d);
    }catch(e){
        set("pipeline-status-badge","Status unavailable");$("pipeline-status-badge").classList.remove("live-ok");
        set("pipeline-message","Could not refresh pipeline state: "+e.message+". Restart Footbot if the new endpoint is unavailable.");
    }finally{pipelineUI.busy=false;$("pipeline-refresh").disabled=false;}
}

function renderPipeline(d){
    const active=d.enabled&&d.provider_configured&&d.worker_running&&!d.configuration_error&&!d.worker_error;
    const status=d.configuration_error?"Configuration error":!d.provider_configured?"Provider token needed":!d.enabled?"Manual mode":d.worker_error?"Worker needs attention":active?"Worker active":"Worker stopped";
    set("pipeline-status-badge",status);$("pipeline-status-badge").classList.toggle("live-ok",active);
    const total=d.competitions.reduce((acc,c)=>{acc.recorded+=c.forecast_summary?.recorded||0;acc.settled+=c.forecast_summary?.settled||0;return acc;},{recorded:0,settled:0});
    const summary=$("pipeline-summary");summary.replaceChildren();
    liveMetric(summary,"Backend scheduler",d.enabled?d.interval_minutes+" min":"Off",d.worker_heartbeat?"Worker heartbeat: "+pipelineTime(d.worker_heartbeat)+" UTC":"Manual synchronization available");
    liveMetric(summary,"Verified feeds",d.competitions.filter(c=>c.feed_status==="ready_at_last_check").length+" / "+d.competitions.length,"Ready at last persisted check; Live Center revalidates before prediction");
    liveMetric(summary,"Auto-recording",d.auto_forecast?"Enabled":"Off",d.auto_forecast?"15 min to "+d.forecast_hours+" h before kickoff":"Separate opt-in; manual forecasts still available");
    liveMetric(summary,"Forecast records",total.recorded+" / "+total.settled,"Recorded / settled across competitions; no pooled model scores");
    const text=d.configuration_error||d.worker_error||(d.provider_backoff_until?"Provider rate-limit backoff until "+pipelineTime(d.provider_backoff_until)+" UTC.":!d.provider_configured?"Connect a provider token to synchronize real data. No synthetic fixtures or forecasts are added.":!d.enabled?"Backend scheduling is off. Enable it in the server environment or synchronize manually from Live Center.":active?"The backend worker continues while the server is running, even when this browser tab is closed.":"Scheduling is configured but the worker is not running. Restart the server.");
    set("pipeline-message",text);
    const leagues=$("pipeline-leagues");leagues.replaceChildren();
    for(const c of d.competitions){
        const btn=node("button",pretty(c.competition),"text-button pipeline-league-button");btn.type="button";
        btn.addEventListener("click",()=>{$("live-competition").value=c.competition;openTab("tab-live");});
        const feed=c.last_run?.status==="running"?"running":c.feed_status;
        const age=Number.isFinite(c.oldest_snapshot_age_hours)?num(c.oldest_snapshot_age_hours,1)+" h":"-";
        const count=c.forecast_summary?c.forecast_summary.recorded+" / "+c.forecast_summary.settled:"-";
        row(leagues,[btn,pipelineBadge(feed),pipelineTime(c.last_completed_sync?.finished_at),age,pipelineNext(c,d),count]);
    }
    const runs=$("pipeline-runs");runs.replaceChildren();
    if(!d.recent_runs.length)emptyRow(runs,"No tracked synchronization attempts yet.",6);
    for(const r of d.recent_runs){
        const detail=r.details||{},first=detail.coverage_issues?.[0];
        const message=(detail.message||"Awaiting completion")+(first?" · "+first:"");
        row(runs,[pipelineTime(r.started_at),pretty(r.competition),pretty(r.trigger),pipelineBadge(r.status),detail.forecasts_recorded??"-",message]);
    }
    const selector=$("pipeline-group"),previous=selector.value;
    selector.replaceChildren(...d.evaluation.map(g=>new Option(pretty(g.competition)+" · "+g.model+" · "+g.capture_policy+" · "+g.group_id.slice(0,8),g.group_id)));
    selector.disabled=!d.evaluation.length;
    if(!d.evaluation.length)selector.add(new Option("No forecasts",""));
    else if(d.evaluation.some(g=>g.group_id===previous))selector.value=previous;
    renderPipelineEvaluation();
}

function renderPipelineEvaluation(){
    const d=pipelineUI.data;if(!d)return;
    const g=d.evaluation.find(x=>x.group_id===$("pipeline-group").value);
    const metrics=$("pipeline-eval-metrics");metrics.replaceChildren();
    $("pipeline-eval-detail").hidden=!g?.metrics.settled;
    set("pipeline-eval-policy",d.evaluation_note);
    if(!g){
        set("pipeline-eval-note","No prospective forecasts have been recorded. Metrics remain unavailable until real fixtures settle.");
        set("pipeline-reference","");
        for(const label of ["Settled","Accuracy","Log loss","Brier score","Calibration error"])card(metrics,label,label==="Settled"?"0":"-");
        return;
    }
    const m=g.metrics;
    set("pipeline-eval-note",g.model+" · "+pretty(g.capture_policy)+" · "+m.sample_status+" · "+m.settled+" settled of "+m.recorded+" recorded.");
    for(const [label,value] of [["Settled",m.settled],["Pending",m.pending],["Excluded",m.excluded],["Accuracy",pct(m.accuracy)],["Log loss",num(m.log_loss,4)],["Brier score",num(m.brier_score,4)],["Calibration error",pct(m.ece)],["Mean forecast lead",Number.isFinite(m.average_lead_hours)?num(m.average_lead_hours,1)+" h":"-"]])card(metrics,label,String(value));
    set("pipeline-reference",m.settled?"Same-sample references: always-home accuracy "+pct(m.always_home_accuracy)+"; uniform probabilities log loss "+num(m.uniform_log_loss,4)+", Brier "+num(m.uniform_brier_score,4)+". Last 30 days: "+g.last_30_days.settled+" settled, "+pct(g.last_30_days.accuracy)+" accuracy.":"Waiting for valid regulation-time settlements; no live scores are calculated yet.");
    const cls=$("pipeline-class-metrics"),cal=$("pipeline-calibration");cls.replaceChildren();cal.replaceChildren();
    for(const c of m.classes)row(cls,[pretty(c.outcome),c.actual,c.predicted,pct(c.recall)]);
    for(const b of m.calibration)row(cal,[(b.lower*100)+"–"+(b.upper*100)+"%",b.count,pct(b.mean_confidence),pct(b.accuracy)]);
}

document.addEventListener("DOMContentLoaded",()=>{
    $("pipeline-refresh").addEventListener("click",loadPipeline);
    $("pipeline-group").addEventListener("change",renderPipelineEvaluation);
    // Read-only status polling; the worker, not the browser, synchronizes provider data.
    setInterval(()=>{if(state.activeTab==="tab-pipeline"&&!document.hidden)loadPipeline();},30000);
});
