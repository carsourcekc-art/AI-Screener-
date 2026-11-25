const assert = require('node:assert/strict');
const publish = require('./screener-progress.cjs');
async function render(runs, runId=0, state='in_progress', conflict=false) {
  let page, writes=0;
  process.env.DISPLAY_STATE = state;
  const github = {rest: {actions: {listWorkflowRuns: async () => ({data: {workflow_runs: runs}})},
    repos: {getContent: async () => ({data: {sha:'current', content:''}}),
      createOrUpdateFileContents: async a => {writes++; if(conflict && writes === 1) throw {status:409}; page=Buffer.from(a.content,'base64').toString();}}}};
  await publish({github, context:{repo:{owner:'owner',repo:'repo'},runId,runNumber:10}});
  return {page,writes};
}
(async () => {
  const run = {id:1,run_number:7,status:'in_progress',created_at:'2026-11-25T10:00:00Z',html_url:'https://github.com/owner/repo/actions/runs/1'};
  let a=await render([run]); assert(a.page.includes('Running')); assert(a.page.includes(run.html_url));
  a=await render([run],1,'failure',true); assert(a.page.includes('Finished with issues')); assert.equal(a.writes,2);
  a=await render([run,{...run,id:2,run_number:8,status:'pending'}]); assert(a.page.includes('Waiting'));
  a=await render([]); assert(a.page.includes('No runs yet'));
  console.log('Progress links, current and waiting states, completion, and conflict recovery passed.');
})().catch(e=>{console.error(e);process.exit(1)});
