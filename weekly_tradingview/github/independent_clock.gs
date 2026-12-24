// Independent Google Apps Script clock for the existing TradingView Screener.
// Install only after the expected_date workflow change is deployed on main.
// GITHUB_TOKEN must be a private script property, never committed. Scope Actions write and Contents read to the original repository only.
// No GPT, no collector changes, no Drive credential or destination changes.

function collectionSlot(localDate, localTime) {
  const [hour, minute] = localTime.split(':').map(Number);
  const minutes = hour * 60 + minute;
  if (minutes >= 360 && minutes < 1230) return null;
  const day = new Date(localDate + 'T00:00:00Z');
  if (minutes < 360) day.setUTCDate(day.getUTCDate() - 1);
  if (day.getUTCDay() === 0 || day.getUTCDay() === 6) return null;
  return { date: day.toISOString().slice(0,10), phase: minutes >= 1230 && minutes < 1305 ? 'primary' : 'backup' };
}

function driveVerified(body, date) {
  if (typeof body !== 'string') return false;
  const revision = body.match(/^Current revision ([0-9a-f]{24})\s*$/m);
  const verified = body.match(/^Drive verified revision ([0-9a-f]{64})\s*$/m);
  return !!(revision && verified && verified[1].startsWith(revision[1]) &&
    body.split(/\r?\n/).some(line => line.startsWith('| ' + date + ' |')));
}

function nextClockAction(slot, state, body, runs) {
  if (!slot) return 'outside';
  if (state.date === slot.date && state.complete) return 'complete';
  if (driveVerified(body, slot.date)) return 'verified';
  if (state.date === slot.date && state[slot.phase]) return 'already_requested';
  if (runs.some(run => run.status !== 'completed')) return 'active';
  return 'dispatch';
}

function githubRequest(path, method, payload, allowMissing) {
  const token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  if (!token) throw new Error('Configure GITHUB_TOKEN in private script properties first.');
  const options = { method: method || 'get', headers: {
    Authorization: 'Bearer ' + token,
    Accept: 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28'
  }, muteHttpExceptions: true, followRedirects: false };
  if (payload) {
    options.contentType = 'application/json';
    options.payload = JSON.stringify(payload);
  }
  const result = UrlFetchApp.fetch('https://api.github.com/repos/carsourcekc-art/AI-Screener-' + path, options);
  const status = result.getResponseCode();
  if (status === 404 && allowMissing) return null;
  if (status < 200 || status >= 300) throw new Error('GitHub request failed: HTTP ' + status);
  const raw = result.getContentText();
  return raw ? JSON.parse(raw) : null;
}

function checkScreenerSchedule() {
  const now = new Date();
  const slot = collectionSlot(Utilities.formatDate(now, 'America/Chicago', 'yyyy-MM-dd'),
    Utilities.formatDate(now, 'America/Chicago', 'HH:mm'));
  if (!slot) return;
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    const props = PropertiesService.getScriptProperties();
    const stored = JSON.parse(props.getProperty('CLOCK_STATE') || '{}');
    const state = stored.date === slot.date ? stored : { date: slot.date };
    if (state.complete) return;
    const release = githubRequest('/releases/tags/daily-csv-' + slot.date.slice(0,7), 'get', null, true);
    const body = release ? release.body : '';
    if (driveVerified(body, slot.date)) {
      state.complete = true;
      props.setProperty('CLOCK_STATE', JSON.stringify(state));
      console.log('Confirmed Drive delivery for ' + slot.date);
      return;
    }
    if (state[slot.phase]) return; // Continue checking receipt, but never issue the same phase twice.
    // Include all recent workflow runs, not just clock-triggered ones.
    const response = githubRequest('/actions/workflows/tradingview_weekly.yml/runs?branch=main&per_page=50');
    if (!response || !Array.isArray(response.workflow_runs)) throw new Error('Invalid workflow runs response.');
    if (nextClockAction(slot, state, body, response.workflow_runs) !== 'dispatch') return;
    // The existing workflow must support expected_date before this clock is installed.
    githubRequest('/actions/workflows/tradingview_weekly.yml/dispatches', 'post', {
      ref: 'main', inputs: { mode: 'recovery', expected_date: slot.date }
    });
    state[slot.phase] = now.toISOString();
    props.setProperty('CLOCK_STATE', JSON.stringify(state));
    console.log('Requested ' + slot.phase + ' recovery for ' + slot.date);
  } finally {
    lock.releaseLock();
  }
}

function installScreenerClock() {
  const workflow = githubRequest('/actions/workflows/tradingview_weekly.yml');
  if (!workflow || workflow.state !== 'active') throw new Error('Original workflow is not active.');
  const contents = githubRequest('/contents/.github/workflows/tradingview_weekly.yml?ref=main');
  const yaml = Utilities.newBlob(Utilities.base64Decode(contents.content.replace(/\s/g, ''))).getDataAsString();
  if (!yaml.includes('expected_date:') || !yaml.includes('--expected-date')) throw new Error('Deploy the date guard on main before installing the clock.');
  const old = ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'checkScreenerSchedule');
  if (!old.length) ScriptApp.newTrigger('checkScreenerSchedule').timeBased().everyMinutes(5).create();
  else old.slice(1).forEach(t => ScriptApp.deleteTrigger(t));
  console.log('Independent clock installed; live launch and Drive save still require verification.');
}

function verifyScreenerConnection() {
  const workflow = githubRequest('/actions/workflows/tradingview_weekly.yml');
  if (!workflow || workflow.state !== 'active') throw new Error('Original workflow is not active.');
  console.log('Read access to original active screener confirmed. No dispatch or Drive changes made.');
}
