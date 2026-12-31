// TradingView A only. No HTTP dispatch endpoint; no dispatch unless ENABLED=true.
const ROOT = "https://api.github.com/repos/carsourcekc-art/AI-Screener-";
const WF = "/actions/workflows/tradingview_weekly.yml";
const RECOVERY_TITLE = "TradingView Screener (recovery)";
const MANUAL_TITLE = "TradingView Screener (manual_snapshot)";
const fmt = new Intl.DateTimeFormat("en-US", {timeZone:"America/Chicago",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
export function slot(now) {
  const p=Object.fromEntries(fmt.formatToParts(now).map(x=>[x.type,x.value]));
  const minutes=Number(p.hour)*60+Number(p.minute);
  const day=new Date(Date.UTC(+p.year,+p.month-1,+p.day));
  if (minutes<360) day.setUTCDate(day.getUTCDate()-1);
  else if (minutes<1223) return null;
  if ([0,6].includes(day.getUTCDay())) return null;
  return {date:day.toISOString().slice(0,10),phase:minutes>=1223&&minutes<1307?"primary":"backup"};
}
export function verified(body,date) {
  const rev=body.match(/^Current revision ([0-9a-f]{24})$/m)?.[1];
  return !!rev && body.split(/\r?\n/).some(x=>x.startsWith("| "+date+" |")) &&
    new RegExp("^Drive verified revision "+rev+"[0-9a-f]{40}$","m").test(body);
}
export function decision(runs,day,phase) {
  if(runs.some(r=>r.status!=="completed")) return "active";
  const relevant=runs.filter(r=>r.event==="workflow_dispatch" &&
    [RECOVERY_TITLE,MANUAL_TITLE].includes(r.display_title) && slot(new Date(r.created_at))?.date===day);
  if(phase==="primary" && relevant.length) return "primary-already-attempted";
  if(phase==="backup" && relevant.some(r=>slot(new Date(r.created_at))?.phase==="backup")) return "backup-already-attempted";
  return "dispatch";
}
async function github(env,path,opts={}) {
  const r=await fetch(ROOT+path,{...opts,headers:{"Authorization":"Bearer "+env.GITHUB_TOKEN,"Accept":"application/vnd.github+json","User-Agent":"TradingView-A-Scheduler","X-GitHub-Api-Version":"2022-11-28",...(opts.headers||{})}});
  if(r.status===404 && opts.allow404) return null;
  if(!r.ok) throw new Error("GitHub "+r.status+" at "+path.split("?")[0]);
  if(r.status===204) return {};
  return r.json();
}
export async function tick(env,now=new Date()) {
  if(env.ENABLED!=="true") return "disabled";
  if(!env.GITHUB_TOKEN) throw new Error("GitHub credential missing");
  const due=slot(now);
  if(!due) return "outside-window";
  const workflow=await github(env,WF);
  if(workflow.state!=="active" || workflow.path!==".github/workflows/tradingview_weekly.yml") throw new Error("Wrong or disabled workflow");
  // If the monthly release doesn't exist yet, proceed to run status check; permission failures throw.
  const release=await github(env,"/releases/tags/daily-csv-"+due.date.slice(0,7),{allow404:true});
  if(release && verified(release.body||"",due.date)) return "saved";
  const result=await github(env,WF+"/runs?branch=main&per_page=100");
  if(!Array.isArray(result.workflow_runs)) throw new Error("No workflow history");
  const action=decision(result.workflow_runs,due.date,due.phase);
  if(action!=="dispatch") return action;
  // Native recovery mode checks verified Drive receipts again under existing GitHub concurrency.
  await github(env,WF+"/dispatches",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({ref:"main",inputs:{mode:"recovery"}})});
  return "dispatched-"+due.phase+"-"+due.date;
}
export default {
  async scheduled(controller,env) { console.log(await tick(env)); },
  async fetch() { return new Response("Scheduler has no public execution endpoint.",{status:404}); }
};
