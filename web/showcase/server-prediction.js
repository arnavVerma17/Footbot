"use strict";

// Loaded only by the FastAPI shell, not the offline Pages bundle.
(() => {
  const near = (a,b) => Math.abs(a-b) < 1e-9;
  const probability = x => Number.isFinite(x) && x >= 0 && x <= 1;
  const simplex = p => Array.isArray(p) && p.length === 3 && p.every(probability) && near(p.reduce((a,b)=>a+b,0),1);
  const count = x => Number.isSafeInteger(x) && x >= 0;
  const date = x => typeof x === "string" && /^\d{4}-\d{2}-\d{2}$/.test(x) && Number.isFinite(Date.parse(x));
  const same = (a,b) => Array.isArray(a) && Array.isArray(b) && a.length===b.length && a.every((v,i)=>v===b[i]);
  const validContext = t => t && count(t.games) && count(t.recent_matches) && t.recent_matches <= 8 &&
    Number.isFinite(t.elo) && Number.isFinite(t.points_per_game) && Number.isFinite(t.goal_difference) && date(t.last_seen) &&
    Array.isArray(t.recent_form) && t.recent_form.length===t.recent_matches && t.recent_form.every(v=>["W","D","L"].includes(v));

  async function request(path, signal, fetcher=fetch) {
    try {
      return await fetcher(path,{method:"GET",credentials:"omit",redirect:"error",cache:"no-store",signal,headers:{Accept:"application/json"}});
    } catch (error) {
      if (signal?.aborted) throw error;
      throw new Error("Cannot reach the Footbot server. If using a local preview, start the Python server and keep its terminal running, then retry.");
    }
  }

  function validate(body, selection, model) {
    const invalid = () => { throw new Error("Prediction response did not match the verified archive. Reload and retry."); };
    if (!body || body.model!==(selection.model || "logistic") || Object.entries(selection).some(([key,value]) => body[key]!==value) ||
        body.model_version!==model.version || body.snapshot_sha256!==model.snapshot_sha256 || body.data_as_of!==model.data_as_of ||
        !same(body.classes,model.classes) || !simplex(body.probabilities) || !simplex(body.standard_probabilities) || !simplex(body.reference)) invalid();
    const p=body.probabilities, s=body.standard_probabilities, decisive=selection.mode==="decisive";
    if (decisive ? p[1]!==0 || body.reference[1]!==0 || s[0]+s[2]<=0 || !near(p[0],s[0]/(s[0]+s[2])) || !near(p[2],s[2]/(s[0]+s[2])) : p.some((v,i)=>!near(v,s[i]))) invalid();
    if (!Array.isArray(body.contributions) || body.contributions.length!==5 || body.contributions.some((item,i)=>!item ||
        item.feature!==model.features[i+1] || !Array.isArray(item.values) || item.values.length!==3 ||
        item.values.some(v=>!Number.isFinite(v) || Math.abs(v)>1) || !near(item.values.reduce((a,b)=>a+b,0),0) || decisive && item.values[1]!==0)) invalid();
    if (p.some((v,i)=>!near(v,body.reference[i]+body.contributions.reduce((sum,item)=>sum+item.values[i],0)))) invalid();
    if (!validContext(body.home_context) || !validContext(body.away_context)) invalid();
    const h=body.head_to_head;
    if (!h || ![h.played,h.home_wins,h.draws,h.away_wins,h.home_goals,h.away_goals].every(count) ||
        h.played!==h.home_wins+h.draws+h.away_wins || (h.played ? !date(h.last_seen) : h.last_seen!==null)) invalid();
    const bins=decisive ? model.report.decisive_reliability : model.report.reliability, top=Math.max(...p);
    const expected=bins.find(b=>b.low<=top && (top<b.high || b.high===top && top===1)) || null;
    const band=body.reliability_band;
    if (expected===null ? band!==null : !band || Object.keys(expected).some(k=>expected[k]!==band[k])) invalid();
    return {standard:s, probabilities:p, explanation:{reference:body.reference,probabilities:p,contributions:body.contributions},
      contexts:{[selection.home]:body.home_context,[selection.away]:body.away_context},
      meetings:{played:h.played,homeWins:h.home_wins,draws:h.draws,awayWins:h.away_wins,homeGoals:h.home_goals,awayGoals:h.away_goals,lastSeen:h.last_seen},
      reliability:band};
  }

  async function predict(selection, model, signal, fetcher=fetch) {
    const params=new URLSearchParams({competition:selection.competition,home:selection.home,away:selection.away,
      neutral:String(selection.neutral),mode:selection.mode});
    if (selection.model) params.set("model",selection.model);
    const response=await request(`/api/public/predict?${params}`,signal,fetcher);
    if (!response.ok) {
      throw new Error(response.status===429 ? "Prediction request limit reached. Wait a minute, then retry." : "Prediction service unavailable. Retry in a moment.");
    }
    if (!response.headers.get("content-type")?.startsWith("application/json")) throw new Error("Unexpected prediction response. Reload and retry.");
    return validate(await response.json(),selection,model);
  }
  function validateFixtures(body) {
    const codes=["ucl","en","es","de","it","fr"], states=["disabled","waiting","unavailable","expired","fresh","stale"];
    const timestamp=v=>typeof v==="string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(v) && Number.isFinite(Date.parse(v));
    const club=v=>typeof v==="string" && v.trim().length>0 && v.length<=100;
    const fail=()=>{throw new Error("Invalid fixture schedule response.");};
    if(!body || typeof body.enabled!=="boolean" || body.source!=="football-data.org" || body.attribution!=="Football data provided by the Football-Data.org API" || body.window_days!==7 || body.refresh_minutes!==15 || !body.competitions || Object.keys(body.competitions).length!==codes.length)fail();
    for(const code of codes){
      const c=body.competitions[code];
      if(!c || !states.includes(c.state) || body.enabled===(c.state==="disabled") || (c.observed_at!==null&&!timestamp(c.observed_at)) || !Array.isArray(c.matches) || c.matches.length>=100)fail();
      if(["fresh","stale"].includes(c.state) ? !timestamp(c.observed_at) : c.matches.length!==0)fail();
      const ids=new Set();
      for(const m of c.matches){
        if(!m || !count(m.id) || m.id===0 || ids.has(m.id) || !timestamp(m.kickoff_utc) || !club(m.home) || !club(m.away) || m.home===m.away || !["TIMED","SCHEDULED"].includes(m.status))fail();
        const link=m.archive_link;
        if(link!==null && (!link || !club(link.home) || !club(link.away) || link.home===link.away || !date(link.data_as_of)))fail();
        ids.add(m.id);
      }
    }
    return body;
  }
  async function fixtures(signal,fetcher=fetch){
    const response=await request("/api/public/fixtures",signal,fetcher);
    if(!response.ok || !response.headers.get("content-type")?.startsWith("application/json"))throw new Error("Schedule service unavailable.");
    return validateFixtures(await response.json());
  }
  async function fixturePrediction(competition, match, observedAt, mode, model, signal, fetcher=fetch) {
    const link=match.archive_link;
    if(!link || link.data_as_of!==model.data_as_of || !Object.hasOwn(model.teams,link.home) || !Object.hasOwn(model.teams,link.away))throw new Error("Fixture clubs could not be linked to this model.");
    const params=new URLSearchParams({competition,fixture_id:String(match.id),observed_at:observedAt,mode});
    const response=await request(`/api/public/fixture-predict?${params}`,signal,fetcher);
    if(!response.ok)throw new Error(response.status===409 || response.status===404 ? "The fixture snapshot changed. Check the cached schedule again." : response.status===429 ? "Prediction request limit reached. Wait a minute." : "Fixture prediction unavailable.");
    if(!response.headers.get("content-type")?.startsWith("application/json"))throw new Error("Unexpected prediction response.");
    const body=await response.json(), fixture=body?.fixture;
    if(!fixture || body.observed_at!==observedAt || body.forecast_type!=="fixture-linked historical scenario" ||
       body.venue_assumption!=="Listed home advantage assumed; actual venue not verified." ||
       ["id","kickoff_utc","home","away","status"].some(k=>fixture[k]!==match[k]) ||
       !fixture.archive_link || ["home","away","data_as_of"].some(k=>fixture.archive_link[k]!==link[k]))throw new Error("Prediction no longer matches this cached fixture.");
    return validate(body,{competition,home:link.home,away:link.away,neutral:false,mode},model);
  }
  function validateTeamIntelligence(body,selection,model) {
    const invalid=()=>{throw new Error("Club intelligence did not match the verified archive. Retry.");};
    if(!body||Object.entries(selection).some(([k,v])=>body[k]!==v)||body.snapshot_sha256!==model.snapshot_sha256||body.data_as_of!==model.data_as_of||
       !validContext(body.home_context)||!validContext(body.away_context))invalid();
    const h=body.head_to_head, names=Object.keys(model.teams);
    if(!h||![h.played,h.home_wins,h.draws,h.away_wins,h.home_goals,h.away_goals].every(count)||h.played!==h.home_wins+h.draws+h.away_wins||(h.played?!date(h.last_seen):h.last_seen!==null))invalid();
    if(!Array.isArray(body.ratings)||body.ratings.length!==names.length||new Set(body.ratings.map(r=>r?.club)).size!==names.length||
       body.ratings.some((r,i)=>!r||!Object.hasOwn(model.teams,r.club)||!Number.isFinite(r.elo)||!count(r.games)||!date(r.last_seen)||(i>0&&r.elo>body.ratings[i-1].elo)))invalid();
    for(const [name,context] of [[selection.home,body.home_context],[selection.away,body.away_context]]){
      const rating=body.ratings.find(r=>r.club===name);
      if(!rating||rating.elo!==context.elo||rating.games!==context.games||rating.last_seen!==context.last_seen)invalid();
    }
    return body;
  }
  async function teamIntelligence(selection,model,signal,fetcher=fetch) {
    const response=await request(`/api/public/team-intelligence?${new URLSearchParams(selection)}`,signal,fetcher);
    if(!response.ok||!response.headers.get("content-type")?.startsWith("application/json"))throw new Error("Club intelligence unavailable. Retry.");
    return validateTeamIntelligence(await response.json(),selection,model);
  }
  const client=Object.freeze({request,predict,validate,fixtures,validateFixtures,fixturePrediction,teamIntelligence,validateTeamIntelligence});
  if (typeof module === "object" && module.exports) module.exports=client;
  else window.FOOTBOT_SERVER=client;
})();
