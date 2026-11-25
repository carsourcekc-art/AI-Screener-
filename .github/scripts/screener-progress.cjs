// Publish only when a run starts or finishes. No polling or market data calls.
module.exports = async ({github, context}) => {
  const {owner, repo} = context.repo;
  const {data} = await github.rest.actions.listWorkflowRuns({owner, repo,
    workflow_id: 'streamlined-screener.yml', per_page: 10});
  const url = `https://github.com/${owner}/${repo}`;
  const labels = {queued: 'Waiting', pending: 'Waiting', waiting: 'Waiting',
    requested: 'Waiting', in_progress: 'Running', success: 'Finished',
    failure: 'Finished with issues', cancelled: 'Canceled', timed_out: 'Timed out'};
  const runs = data.workflow_runs.filter(r => r.status !== 'completed').sort((a, b) =>
    (a.status === 'in_progress' ? 0 : 1) - (b.status === 'in_progress' ? 0 : 1)).concat(
    data.workflow_runs.filter(r => r.status === 'completed').slice(0, 1));
  const lines = ['# Run Screener', '', '## Current run and progress', '',
    '| Run | Status | Started (Central) |', '| :--- | :--- | :--- |'];
  for (const r of runs) {
    const state = r.id === context.runId ? process.env.DISPLAY_STATE : r.conclusion || r.status;
    const started = new Intl.DateTimeFormat('en-US', {timeZone: 'America/Chicago',
      month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'}).format(new Date(r.created_at));
    lines.push(`| [Run ${r.run_number}: view progress](${r.html_url}) | ${labels[state] || state} | ${started} |`);
  }
  if (!runs.length) lines.push('| No runs yet | Ready | |');
  lines.push('', 'Tap a run above, then **collect** to see its current step, elapsed time and any errors.',
    'Refresh this page after starting a run. It updates when the runner starts and when it finishes.', '',
    `## [START SCREENER](${url}/actions/workflows/streamlined-screener.yml)`, '',
    'Tap **Run workflow**, then the green **Run workflow** button. Use branch **main**.',
    'Tap once. An additional tap starts another run which waits its turn.', '',
    '## [PAST RESULTS](screener_results/README.md)', '',
    'One Excel workbook per run: Micro, Small, Mid, Finviz and Market Report.', '');
  const content = Buffer.from(lines.join('\n')).toString('base64');
  for (let attempt = 0; attempt < 3; attempt++) {
    const {data: file} = await github.rest.repos.getContent({owner, repo, path: 'SCREENER_START_HERE.md', ref: 'main'});
    if (file.content.replace(/\s/g, '') === content) return;
    try {
      await github.rest.repos.createOrUpdateFileContents({owner, repo, path: 'SCREENER_START_HERE.md',
        branch: 'main', sha: file.sha, content, message: `Show progress for screener run ${context.runNumber}`});
      return;
    } catch (error) {
      if (![409, 422].includes(error.status) || attempt === 2) throw error;
    }
  }
};
