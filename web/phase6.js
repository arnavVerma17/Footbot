"use strict";
let monitoringReport=null,monitoringLoading=false;
const signed=(v,d=3)=>Number.isFinite(v)?(v>=0?"+":"")+v.toFixed(d):"–";
const humanFeature=name=>pretty(name).replace(/^./,c=>c.toUpperCase());
function renderForecastDiagnostics(data){
  const panel=$("forecast-diagnostics");panel.hidden=!data?.diagnostics||!data?.score_distribution;
  for(const id of ["uncertainty-metrics","forecast-context","scoreline-bars","scoreline-metrics"])$(id).replaceChildren();
  if(panel.hidden)return;
  const d=data.diagnostics,s=data.score_distribution,c=d.context;
  set("uncertainty-label",d.separation+" contest");card($("uncertainty-metrics"),"Top-two margin",(d.probability_margin*100).toFixed(1)+" pp");
  card($("uncertainty-metrics"),"Normalized entropy",pct(d.normalized_entropy));
  for(const [label,home,away] of [["Historical Elo",num(c.home_elo,1),num(c.away_elo,1)],["Recent points",c.home_form_points+" / "+c.home_form_matches*3,c.away_form_points+" / "+c.away_form_matches*3]]){
    const line=node("div",undefined,"context-row");line.append(node("strong",home),node("span",label),node("strong",away));$("forecast-context").append(line);
  }
  for(const item of [...s.scorelines,{score:"Other",probability:s.remaining_probability}]){
    const line=node("div",undefined,"scoreline-row");line.append(node("span",item.score),progress(item.probability*100),node("strong",pct(item.probability)));$("scoreline-bars").append(line);
  }
  card($("scoreline-metrics"),"Both teams score",pct(s.both_teams_score));card($("scoreline-metrics"),"3+ total goals",pct(s.three_plus_goals));
}
function monitorFlag(text){const tone=text==="high"||text==="review"?"warn":text==="watch"||text==="insufficient sample"?"neutral":"clear";return node("span",text,"monitor-flag "+tone);}
function clearMonitor(){for(const id of ["monitor-summary","monitor-alerts","monitor-forecast","monitor-calibration","monitor-input","monitor-timeline","monitor-leagues","monitor-seasons"])$(id).replaceChildren();}
function populateMonitorScope(){const period=$("monitor-period").value,prev=$("monitor-scope").value,leagues=Object.keys(monitoringReport?.by_league[period]||{});$("monitor-scope").replaceChildren(new Option("All leagues","all"),...leagues.map(l=>new Option(pretty(l),l)));if(leagues.includes(prev))$("monitor-scope").value=prev;}
function renderMonitoring(){
  clearMonitor();if(!monitoringReport)return;
  const report=monitoringReport,period=$("monitor-period").value,scope=$("monitor-scope").value,block=scope==="all"?report.comparisons[period]:report.by_league[period]?.[scope];
  set("monitor-fresh",report.fresh_status==="awaiting newer seasons"?"No imported fresh-season forecasts. Historical comparisons are retrospective, not evidence of live production performance.":"Separate fresh-season monitoring available for frozen forecasts.");
  $("monitor-content").hidden=!block;
  if(!block){set("monitor-status","No fresh-season matches have been evaluated. Import new seasons and run Phases 5 and 6.");return;}
  const cur=block.current,ref=block.reference,d=block.delta;
  set("monitor-reference",report.model+" · reference "+dateLabel(ref.period.start)+" – "+dateLabel(ref.period.end));
  set("monitor-status",(period==="historical_test"?"Retrospective historical test":"Frozen fresh-season evaluation")+" · "+cur.period.rows.toLocaleString()+" matches · "+dateLabel(cur.period.start)+" – "+dateLabel(cur.period.end)+" · "+block.status);
  const summary=$("monitor-summary");card(summary,"Accuracy",pct(cur.accuracy));card(summary,"Accuracy change",signed(d.accuracy*100,2)+" pp");card(summary,"Log loss",num(cur.log_loss,5));card(summary,"Log loss change",signed(d.log_loss,5));card(summary,"Calibration ECE",pct(cur.ece));card(summary,"Monitoring signals",block.alerts.length);
  if(!block.alerts.length)emptyRow($("monitor-alerts"),block.status==="insufficient sample"?"Fewer than "+report.minimum_rows+" matches; no signal classification.":"No thresholds crossed.",4);
  for(const a of block.alerts){const format=v=>a.unit==="rate"?pct(v):num(v,4);row($("monitor-alerts"),[humanFeature(a.signal),monitorFlag(a.level),format(a.value),format(a.threshold)]);}
  for(const [name,v] of Object.entries(block.output_drift))row($("monitor-forecast"),[humanFeature(name),pct(v.reference_mean),pct(v.current_mean),pct(cur.observed_rates[name]),num(v.psi,4)]);
  for(const r of cur.reliability)row($("monitor-calibration"),[pct(r.lower)+" – "+pct(r.upper),r.count,pct(r.confidence),pct(r.accuracy)]);
  for(const [name,v] of Object.entries(block.input_drift).sort((a,b)=>b[1].psi-a[1].psi))row($("monitor-input"),[humanFeature(name),num(v.reference_mean,3),num(v.current_mean,3),pct(v.current_missing_rate),num(v.psi,4)],v.psi>=report.thresholds.psi_high?"monitor-high-row":"");
  const timeline=report.timeline.filter(r=>r.period===period);const max=Math.max(1.2,...timeline.map(r=>r.log_loss))*1.08;
  for(const m of timeline){const cell=node("div",undefined,"monitor-month"),track=node("div",undefined,"monitor-track"),bar=node("div",undefined,"monitor-bar "+(m.status==="review"?"warning":""));bar.style.height=(m.log_loss/max*100)+"%";track.append(bar);const label=node("span",m.month.slice(2));cell.append(node("strong",num(m.log_loss,2)),track,label);cell.title=m.month+" · "+m.matches+" matches · "+m.status;$("monitor-timeline").append(cell);}
  set("monitor-timeline-note","Reference log loss "+num(report.reference.log_loss,5)+". Monthly bars start at zero; amber means review. Windows below "+report.minimum_rows+" matches are descriptive only.");
  for(const [name,entry] of Object.entries(report.by_league[period]||{}))row($("monitor-leagues"),[pretty(name),entry.current.period.rows,pct(entry.current.accuracy),num(entry.current.log_loss,5),entry.alerts.length,monitorFlag(entry.status)]);
  for(const [name,entry] of Object.entries(report.by_season[period]||{}))row($("monitor-seasons"),[name,entry.current.period.rows,pct(entry.current.accuracy),num(entry.current.log_loss,5),entry.alerts.length,monitorFlag(entry.status)]);
}
async function loadMonitoring(){
  if(monitoringReport){renderMonitoring();return;}if(monitoringLoading)return;monitoringLoading=true;
  try{monitoringReport=await api(query("monitoring"));populateMonitorScope();renderMonitoring();}
  catch(error){set("monitor-status",error.message+" Restart the updated backend or regenerate the report.");}
  finally{monitoringLoading=false;}
}
document.addEventListener("DOMContentLoaded",()=>{
  $("monitor-period").addEventListener("change",()=>{populateMonitorScope();renderMonitoring();});
  $("monitor-scope").addEventListener("change",renderMonitoring);
  $("retry-connection").addEventListener("click",()=>window.location.reload());
});
