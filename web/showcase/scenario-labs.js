"use strict";
// Server-only. No remote resources, provider requests or persistent browser data.
(()=>{
  const $=id=>document.getElementById(id), data=window.FOOTBOT_ARCHIVE, meta=data?.scenario_lab;
  if(document.documentElement.dataset.inference!=="server"||!meta||!("AbortController" in window))return;
  const models={ucl:{label:"Champions League",model:data.prediction},...data.domestic_predictions};
  const labels={logistic:"Logistic regression",boosted:"Gradient-boosted trees",ensemble:"Logistic + boosted ensemble"};
  const stages={round_of_16:"Round of 16",quarterfinal:"Quarterfinal",semifinal:"Semifinal",final:"Final",champion:"Champion"};
  const featureNames=["Elo strength","Venue","Recent points","Recent goal difference","Archive experience"];
  const pct=v=>`${(v*100).toFixed(1)}%`, finite=v=>Number.isFinite(v), prob=v=>finite(v)&&v>=0&&v<=1;
  const approx=(a,b)=>Math.abs(a-b)<1e-7;
  const simplex=p=>Array.isArray(p)&&p.length===3&&p.every(prob)&&approx(p.reduce((a,b)=>a+b,0),1);
  const integer=v=>Number.isSafeInteger(v)&&v>=0;
  const ensure=(ok)=>{if(!ok)throw new Error("The response did not match the selected archive or scenario. Retry.");};
  const text=(id,v)=>{$(id).textContent=String(v);};
  const node=(tag,value,cls)=>{const el=document.createElement(tag);if(value!==undefined)el.textContent=String(value);if(cls)el.className=cls;return el;};
  const opts=(id,values,selected)=>{const el=$(id);el.replaceChildren(...values.map(([value,label])=>{const opt=node("option",label);opt.value=String(value);return opt;}));if(selected!==undefined)el.value=String(selected);};
  const row=(values)=>{const tr=node("tr");values.forEach(v=>tr.append(node("td",v)));return tr;};
  const summary=(id,values)=>$(id).replaceChildren(...values.map(([name,value])=>{const card=node("div");card.append(node("span",name),node("strong",value));return card;}));
  const compOptions=Object.entries(models).map(([c,m])=>[c,m.label]);
  const status=(id,message)=>text(id+"-status",message);
  function controller(prefix){
    let job=null,generation=0;const output=$(prefix+"-output"),button=$(prefix+"-run");
    function reset(message){generation++;if(job)job.abort();job=null;button.disabled=false;output.hidden=true;status(prefix,message||"Settings changed. Run again.");}
    async function run(path,params,render){
      reset("Calculating historical scenario…");const id=generation,abort=new AbortController();job=abort;button.disabled=true;
      const timeout=setTimeout(()=>abort.abort(),12000);
      try{
        const response=await window.FOOTBOT_SERVER.request(`${path}?${new URLSearchParams(params)}`,abort.signal);
        if(id!==generation)return;
        if(!response.ok)throw new Error(response.status===429?"Request limit reached. Wait a minute and retry.":response.status===422?"Invalid scenario settings. Check your selections.":"Historical service unavailable. Retry.");
        ensure(response.headers.get("content-type")?.startsWith("application/json"));const body=await response.json();
        if(id!==generation)return;ensure(!abort.signal.aborted);render(body);output.hidden=false;status(prefix,"Scenario ready · archived inputs only");
      }catch(e){if(id===generation){output.hidden=true;status(prefix,abort.signal.aborted?"Request timed out. Retry.":e.message||"Scenario unavailable. Retry.");}}
      finally{clearTimeout(timeout);if(id===generation){job=null;button.disabled=false;}}
    }
    return {reset,run};
  }
  function scoreLab(){
    const ctrl=controller("score");opts("score-competition",compOptions,document.documentElement.dataset.workspace==="tactics"?"en":"ucl");
    for(const id of ["score-home-intensity","score-away-intensity"])opts(id,meta.intensities.map(v=>[v,`${v}%${v===100?" · baseline":""}`]),100);
    const defaults={ucl:["Real Madrid","Liverpool"],en:["Arsenal FC","Liverpool FC"]};
    function clubs(){const code=$("score-competition").value, names=Object.keys(models[code].model.teams), pair=defaults[code]||[];
      opts("score-home",names.map(n=>[n,n]),names.includes(pair[0])?pair[0]:names[0]);opts("score-away",names.map(n=>[n,n]),names.includes(pair[1])?pair[1]:names[1]);ctrl.reset("Choose clubs and run a scenario.");}
    $("score-competition").addEventListener("change",clubs);clubs();
    for(const id of ["score-home","score-away","score-neutral","score-home-intensity","score-away-intensity"])$(id).addEventListener("change",()=>ctrl.reset());
    $("score-run").addEventListener("click",()=>{
      const competition=$("score-competition").value,home=$("score-home").value,away=$("score-away").value,neutral=$("score-neutral").checked,home_intensity=Number($("score-home-intensity").value),away_intensity=Number($("score-away-intensity").value),model=models[competition].model;
      if(home===away){ctrl.reset("Choose two different clubs.");return;}
      ctrl.run("/api/public/score-scenario",{competition,home,away,neutral,home_intensity,away_intensity},body=>{
        ensure(body&&body.competition===competition&&body.home===home&&body.away===away&&body.neutral===neutral&&body.home_intensity===home_intensity&&body.away_intensity===away_intensity&&body.snapshot_sha256===model.snapshot_sha256&&body.data_as_of===model.data_as_of&&body.model_version==="public-poisson-form-v1"&&simplex(body.probabilities)&&simplex(body.baseline_probabilities)&&prob(body.both_score)&&prob(body.over_2_5));
        for(const key of ["baseline_rates","scenario_rates"])ensure(Array.isArray(body[key])&&body[key].length===2&&body[key].every(v=>finite(v)&&v>=.15&&v<=5));
        ensure(Array.isArray(body.top_scorelines)&&body.top_scorelines.length===8&&body.top_scorelines.every(v=>integer(v.home_goals)&&integer(v.away_goals)&&v.home_goals<=16&&v.away_goals<=16&&prob(v.probability))&&prob(body.other_score_probability)&&approx(body.top_scorelines.reduce((a,b)=>a+b.probability,0)+body.other_score_probability,1));
        const e=body.evaluation;ensure(e&&e.matches===meta.goal_reports[competition].matches&&finite(e.score_log_loss)&&finite(e.mean_absolute_goals_error)&&prob(e.outcome_accuracy));
        summary("score-summary",[[`${home} goal estimate`,body.scenario_rates[0].toFixed(2)],[`${away} goal estimate`,body.scenario_rates[1].toFixed(2)],["Both teams score / 3+ goals",`${pct(body.both_score)} / ${pct(body.over_2_5)}`]]);
        $("score-outcomes").replaceChildren(...[home,"Draw",away].map((name,i)=>row([name,pct(body.baseline_probabilities[i]),pct(body.probabilities[i])])));
        $("score-lines").replaceChildren(...body.top_scorelines.map(v=>row([`${v.home_goals} – ${v.away_goals}`,pct(v.probability)])),row(["All other scores",pct(body.other_score_probability)]));
        text("score-evaluation",`Historical goal model · ${e.matches} held-out matches (${e.seasons.join(" / ")}) · outcome accuracy ${pct(e.outcome_accuracy)} · mean absolute goal error ${e.mean_absolute_goals_error.toFixed(2)} · exact-score log loss ${e.score_log_loss.toFixed(3)}.`);
        text("score-scope",`Frozen archive: ${body.data_as_of}. Separate independent Poisson goal model, not the classifier; intensity is a hypothetical rate multiplier, not a measured tactical effect or shot-based xG.`);
      });
    });
  }
  function tournamentLab(){
    const ctrl=controller("tournament"),names=meta.tournament_clubs,snapshot=data.prediction.snapshot_sha256;
    opts("tournament-trials",meta.trials.map(n=>[n,n]),500);opts("tournament-season",meta.league_seasons.map(v=>[v.season,v.season]));
    function cutoff(){const s=meta.league_seasons.find(v=>v.season===$("tournament-season").value);text("league-cutoff",`${s.fixtures} archived fixtures · preseason goal state through ${s.rating_cutoff}. Actual season outcomes are not used.`);}
    function slots(){const size=Number($("tournament-size").value),defaults=meta.tournament_defaults[String(size)];$("tournament-clubs").replaceChildren(...Array.from({length:size},(_,i)=>{const wrap=node("div",undefined,"field"),label=node("label",`Slot ${i+1} · Tie ${Math.floor(i/2)+1}`),select=node("select");select.id=`bracket-club-${i}`;label.htmlFor=select.id;select.append(...names.map((name,index)=>{const opt=node("option",name);opt.value=String(index);return opt;}));select.value=String(names.indexOf(defaults[i]));select.addEventListener("change",()=>ctrl.reset());wrap.append(label,select);return wrap;}));ctrl.reset();}
    $("tournament-size").addEventListener("change",slots);slots();cutoff();
    $("tournament-format").addEventListener("change",()=>{const league=$("tournament-format").value==="league";$("league-settings").hidden=!league;$("knockout-settings").hidden=league;ctrl.reset();});
    $("tournament-season").addEventListener("change",()=>{cutoff();ctrl.reset();});for(const id of ["tournament-trials","tournament-seed"])$(id).addEventListener("input",()=>ctrl.reset());
    $("tournament-run").addEventListener("click",()=>{
      const trials=Number($("tournament-trials").value),seedText=$("tournament-seed").value,seed=Number(seedText),league=$("tournament-format").value==="league";
      if(!meta.trials.includes(trials)||!(/^(0|[1-9][0-9]{0,9})$/.test(seedText))||!integer(seed)||seed>4294967295){ctrl.reset("Enter a seed from 0 to 4,294,967,295 and select a trial count.");return;}
      const size=Number($("tournament-size").value),ids=league?[]:Array.from({length:size},(_,i)=>Number($(`bracket-club-${i}`).value)),selected=ids.map(i=>names[i]),season=$("tournament-season").value;
      if(!league&&(new Set(ids).size!==size||selected.some(n=>!n))){ctrl.reset("Select distinct clubs in every bracket slot.");return;}
      const endpoint=league?"/api/public/league-simulation":"/api/public/knockout",params=league?{season,snapshot,trials,seed}:{clubs:ids.join(","),snapshot,trials,seed};
      ctrl.run(endpoint,params,body=>{
        ensure(body&&body.trials===trials&&body.seed===seed&&body.snapshot_sha256===snapshot&&Array.isArray(body.results));
        const set=new Set(body.results.map(r=>r.club));ensure(set.size===body.results.length&&body.results.every(r=>names.includes(r.club)));
        const head=node("tr");let columns,rows;
        if(league){const option=meta.league_seasons.find(s=>s.season===season);ensure(body.season===season&&body.results.length===36&&body.fixtures===option.fixtures&&body.rating_cutoff===option.rating_cutoff&&body.results.every(r=>simplex([r.top8,r.playoff,r.eliminated])&&finite(r.mean_points)&&r.mean_points>=0&&r.mean_points<=24&&finite(r.mean_rank)&&r.mean_rank>=1&&r.mean_rank<=36)&&approx(body.results.reduce((s,r)=>s+r.top8,0),8)&&approx(body.results.reduce((s,r)=>s+r.playoff,0),16));
          columns=["Club","Top 8","Play-off 9–24","Eliminated","Mean points","Mean rank"];rows=body.results.map(r=>row([r.club,pct(r.top8),pct(r.playoff),pct(r.eliminated),r.mean_points.toFixed(1),r.mean_rank.toFixed(1)]));summary("tournament-summary",[["Preseason snapshot",body.rating_cutoff],["Schedule",`${season} · ${body.fixtures} fixtures`],["Seeded trials",trials]]);$("sample-bracket").hidden=true;text("tournament-scope","Historical schedule simulation; simplified points, goal difference and goals scored ranking, then random residual ties. Not official UEFA tiebreaks or today's standings.");
        }else{const expected=Object.keys(stages).slice(5-Math.floor(Math.log2(size)+1));ensure(body.data_as_of===data.data_as_of&&body.clubs.join("|")===selected.join("|")&&body.results.length===size&&selected.every(n=>set.has(n))&&Array.isArray(body.stages)&&body.stages.join("|")===expected.join("|")&&body.results.every(r=>expected.every(s=>prob(r[s])))&&approx(body.results.reduce((s,r)=>s+r.champion,0),1)&&Array.isArray(body.sample_bracket)&&body.sample_bracket.length===size-1);
          for(const tie of body.sample_bracket)ensure(expected.includes(tie.stage)&&selected.includes(tie.a)&&selected.includes(tie.b)&&tie.a!==tie.b&&[tie.a,tie.b].includes(tie.winner)&&prob(tie.a_advance));
          columns=["Club",...expected.map(k=>stages[k])];rows=body.results.map(r=>row([r.club,...expected.map(k=>pct(r[k]))]));summary("tournament-summary",[["Highest title chance",body.results[0].club],["Simulated title probability",pct(body.results[0].champion)],["Seeded trials",trials]]);
          $("sample-rounds").replaceChildren(...expected.filter(s=>s!=="champion").map(stage=>{const group=node("div",undefined,"sample-stage");group.append(node("h3",stages[stage]));for(const tie of body.sample_bracket.filter(t=>t.stage===stage)){const card=node("div",undefined,"sample-tie");card.append(node("span",`${tie.a} vs ${tie.b}`),node("span",`${pct(tie.a_advance)} first-club advance`),node("strong",`Advances: ${tie.winner}`));group.append(card);}return group;}));$("sample-bracket").hidden=false;text("tournament-scope",`Archived goal state through ${body.data_as_of}. Two legs before a neutral final; Poisson extra time, 50/50 penalties, no away-goals rule. Hypothetical bracket and not current qualification odds.`);
        }
        columns.forEach(c=>{const th=node("th",c);th.scope="col";head.append(th);});$("tournament-head").replaceChildren(head);$("tournament-body").replaceChildren(...rows);
      });
    });
  }
  function monitorLab(){
    const ctrl=controller("monitor");let report=null;opts("monitor-competition",compOptions,document.documentElement.dataset.workspace==="monitoring"?"en":"ucl");
    function render(){const season=report.seasons.find(s=>s.season===$("monitor-season").value);ensure(season);summary("monitor-summary",[["Fixed training reference",report.training_seasons.join(" / ")],["Historical test sample",`${season.matches} matches`],["Review sample",season.sample_sufficient?"Sufficient for review":"Small sample"]]);
      $("monitor-models").replaceChildren(...Object.entries(season.models).map(([k,m])=>row([labels[k],pct(m.accuracy),m.log_loss.toFixed(3),m.brier_score.toFixed(3)])));
      $("monitor-drift").replaceChildren(...season.feature_shift.map((d,i)=>{const line=node("div",undefined,"driver-row"),meter=node("meter",undefined,"lab-meter");meter.min=0;meter.max=1;meter.value=d.total_variation;meter.setAttribute("aria-label",`${featureNames[i]} distribution shift`);line.append(node("span",featureNames[i]),meter,node("strong",pct(d.total_variation)));return line;}));
      text("monitor-scope",`Archive through ${report.data_as_of}. Feature distribution shift uses fixed training buckets (0 = identical, 1 = disjoint); no automatic drift threshold. ${report.minimum_review_sample}-match review threshold is a sample-size indicator only. No live drift or recorded forecast outcomes.`);
    }
    $("monitor-competition").addEventListener("change",()=>{report=null;$("monitor-season").disabled=true;ctrl.reset("Load the selected competition report.");});$("monitor-season").addEventListener("change",()=>{if(report)render();});
    $("monitor-run").addEventListener("click",()=>{const competition=$("monitor-competition").value,model=models[competition].model;report=null;$("monitor-season").disabled=true;
      ctrl.run("/api/public/monitoring",{competition},body=>{ensure(body&&body.competition===competition&&body.snapshot_sha256===model.snapshot_sha256&&body.data_as_of===model.data_as_of&&body.training_matches===model.report.train_matches&&body.minimum_review_sample===30&&Array.isArray(body.seasons)&&body.seasons.map(s=>s.season).join("|")===model.report.test_seasons.join("|")&&body.seasons.every(s=>integer(s.matches)&&s.matches>0&&s.sample_sufficient===(s.matches>=30)&&Array.isArray(s.feature_shift)&&s.feature_shift.length===5&&s.feature_shift.every((f,i)=>f.feature===model.features[i+1]&&prob(f.total_variation))&& Object.keys(labels).every(k=>s.models[k]?.matches===s.matches&&prob(s.models[k].accuracy)&&finite(s.models[k].log_loss)&&finite(s.models[k].brier_score))));report=body;opts("monitor-season",body.seasons.map(s=>[s.season,s.season]));$("monitor-season").disabled=false;render();});
    });
  }
  const workspace=document.documentElement.dataset.workspace;
  for(const [page,prefix,init] of [["tactics","score",scoreLab],["tournaments","tournament",tournamentLab],["monitoring","monitor",monitorLab]]){
    if(!workspace||workspace===page){try{init();}catch{status(prefix,"Workbench unavailable. Reload the verified bundle.");}}
  }
})();
