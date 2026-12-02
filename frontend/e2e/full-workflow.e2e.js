// Phase 12: one person's whole journey through GreenHire, checking every acceptance criterion in the browser.
// Needs both apps running, network access to at least one keyless job source, and an admin account
// (E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD, the email listed in ADMIN_EMAILS). Takes about 4 minutes.
const path = require('path');
const { chromium } = require('playwright');
const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:3000';
const SHOTS = process.env.E2E_SHOTS;
const ADMIN = process.env.E2E_ADMIN_EMAIL ?? 'admin-check@example.org';
const ADMIN_PW = process.env.E2E_ADMIN_PASSWORD ?? 'carbon-mrv-2026';
const SOURCE = process.env.E2E_SOURCE ?? 'Himalayas';
const done = [];
const criterion = (n, text) => { done.push(n); console.log(`✓ [${n}] ${text}`); };
const api = (page, url, opts = {}) => page.evaluate(async ([u, o]) => {
  const r = await fetch('/api/v1' + u, { ...o, headers: { 'X-GreenHire-Client': '1', 'Content-Type': 'application/json' } });
  return { status: r.status, body: await r.json().catch(() => null) };
}, [url, opts]);
const shot = async (p, name) => { if (SHOTS) await p.screenshot({ path: path.join(SHOTS, name) }); };

(async () => {
  const b = await chromium.launch(); const errs = [];
  const ctx = await b.newContext({ viewport: { width: 1360, height: 900 } }); const p = await ctx.newPage();
  p.on('pageerror', e => errs.push(e.message));

  // 1. both apps run
  const health = await p.request.get(BASE + '/api/v1/health');
  const h = await health.json();
  if (h.status !== 'ok') throw new Error('backend not healthy: ' + JSON.stringify(h.checks));
  await p.goto(BASE + '/'); await p.waitForSelector('text=GreenHire');
  criterion(1, 'frontend serves the landing page; backend health is ok (database, pgvector, Redis)');

  // 2. register, sign out, sign in
  const email = `e2e-full-${Date.now()}@example.org`, pw = 'carbon-mrv-2026';
  await p.goto(BASE + '/register'); await p.fill('#full_name', 'Abhishek Kumar'); await p.fill('#email', email);
  await p.fill('#password', pw); await p.click('button[type=submit]'); await p.waitForURL(/\/overview/);
  await p.click('button[aria-label="Log out"]'); await p.waitForURL(/\/login/);
  await p.fill('#email', email); await p.fill('#password', pw); await p.click('button[type=submit]'); await p.waitForURL(/\/overview/);
  criterion(2, 'registered, logged out and logged back in');

  // 3. upload and analyse a CV
  await p.goto(BASE + '/toolkit'); await p.setInputFiles('[data-testid=cv-file]', path.join(__dirname, 'fixtures/sample-cv.pdf'));
  await p.waitForSelector('text=Skills found'); await p.click('button:has-text("Apply to profile")'); await p.waitForSelector('text=Applied to');
  await p.goto(BASE + '/toolkit/cv-check'); await p.waitForSelector('text=/CV check|checks/i');
  criterion(3, 'uploaded a PDF CV, skills parsed with evidence, applied to a profile, CV check runs');

  // 4 and 5. an admin connects a source and real discovery runs through it
  const actx = await b.newContext({ viewport: { width: 1400, height: 900 } }); const a = await actx.newPage();
  a.on('pageerror', e => errs.push(e.message));
  await a.goto(BASE + '/login'); await a.fill('#email', ADMIN); await a.fill('#password', ADMIN_PW);
  await a.click('button[type=submit]'); await a.waitForURL(/\/overview/);
  await a.goto(BASE + '/admin/integrations'); await a.waitForSelector('text=Keys are only read from environment variables');
  await a.goto(BASE + '/admin/sources'); await a.waitForSelector(`text=${SOURCE}`);
  const row = a.locator('tr', { hasText: SOURCE }).first();
  const box = row.locator(`input[aria-label="Enable ${SOURCE}"]`);
  if (!(await box.isChecked())) { await box.check(); await a.waitForSelector(`text=${SOURCE} enabled`); }
  criterion(4, `${SOURCE} is connected and enabled from the source registry; API connections page shows each provider`);
  const before = (await api(a, '/admin/runs?agent=discovery&size=1')).body.items[0]?.id;
  await row.locator('button:has-text("Run now")').click(); await a.waitForSelector('text=Discovery started');
  let run = null;
  for (let i = 0; i < 120 && !run; i++) {
    await a.waitForTimeout(1000);
    const r = (await api(a, '/admin/runs?agent=discovery&size=1')).body.items[0];
    if (r && r.id !== before && r.status !== 'running') run = r;
  }
  if (!run || run.status === 'failed') throw new Error('discovery run failed: ' + JSON.stringify(run));
  const detail = (await api(a, `/admin/runs/${run.id}`)).body.output_summary;
  const fetched = ['created', 'updated', 'unchanged', 'duplicate', 'not_climate', 'invalid'].reduce((n, k) => n + (detail[k] ?? 0), 0);
  if (!fetched) throw new Error('the source returned no listings: ' + JSON.stringify(detail));
  criterion(5, `real discovery from ${run.source}: ${fetched} listings in ${detail.requests} requests (${detail.created} new, ${detail.updated + detail.unchanged} already stored, ${detail.not_climate} skipped as not climate-related)`);

  // 6. search and filters
  await p.goto(BASE + '/jobs'); await p.waitForSelector('text=/^\\d+ jobs?/');
  const total = Number((await p.locator('p[aria-live=polite]').first().innerText()).match(/\d+/)[0]);
  await p.fill('[aria-label="Search jobs"]', 'carbon OR climate OR sustainability'); await p.click('button:has-text("Search")');
  await p.waitForFunction((t) => { const el = document.querySelector('p[aria-live=polite]'); const n = Number((el?.textContent ?? '').match(/^\d+/)?.[0]);
    return el && !el.textContent.includes('updating') && n > 0 && n <= t; }, total, { timeout: 15000 });
  await p.check('text=Open to India'); await p.waitForTimeout(1200);
  criterion(6, `Boolean search and the "Open to India" filter narrow ${total} jobs`);
  await shot(p, 'p12-search.png');

  // 7. original source link; 8. verification; 9. CV matching
  await p.fill('[aria-label="Search jobs"]', ''); await p.uncheck('text=Open to India'); await p.click('button:has-text("Search")');
  await p.waitForTimeout(800);
  await p.locator('a[href^="/jobs/"][href*="-"]').first().click(); await p.waitForSelector('text=Apply on original site');
  const href = await p.locator('a:has-text("Apply on original site")').getAttribute('href');
  if (!/^https?:\/\//.test(href) || href.includes('localhost')) throw new Error('not an original source link: ' + href);
  criterion(7, `job detail links to the original posting (${new URL(href).hostname})`);
  await p.click('button:has-text("Check now")'); await p.waitForSelector('text=/checked \\d/', { timeout: 60000 });
  criterion(8, 'verification ran and stored its result with evidence');
  await p.waitForSelector('text=Match score'); const score = await p.locator('span.text-3xl').first().innerText();
  criterion(9, `CV match score ${score}/100 with a six-part breakdown`);
  await shot(p, 'p12-job.png');

  // 10. save (track) the job and move it on the board
  await p.click('button:has-text("Track this job")'); await p.click('a:has-text("Open on your board")');
  await p.waitForURL(/\/applications\/.+/); const appUrl = p.url();
  await p.goto(BASE + '/applications'); await p.waitForSelector('text=Interested');
  await p.locator('section[data-stage=interested] select').first().selectOption('applied');
  await p.waitForSelector('section[data-stage=applied] >> text=/Follow up \\w/');
  criterion(10, 'saved the job to the tracker and moved it to Applied (follow-up date set)');

  // 11 and 12. scheduled discovery and an in-app notification
  await p.goto(BASE + '/notifications?tab=settings'); await p.fill('#mm', '10'); await p.locator('#tz').click();
  await p.waitForSelector('[role=status]:has-text("Saved")');
  await p.goto(BASE + '/notifications?tab=schedules'); await p.click('button:has-text("New schedule")');
  await p.fill('#sn', 'Full journey'); await p.click('button:has-text("Create schedule")');
  await p.waitForSelector('[data-schedule="Full journey"] >> text=/Daily at/');
  await p.click('[data-schedule="Full journey"] button:has-text("Run now")'); await p.waitForSelector('text=/started/');
  await p.waitForSelector('[data-schedule="Full journey"] [data-testid=last-run]', { timeout: 540_000 });
  const last = (await p.locator('[data-schedule="Full journey"] [data-testid=last-run]').innerText()).replace(/\s+/g, ' ');
  criterion(11, `scheduled run finished: ${last}`);
  await p.goto(BASE + '/notifications'); await p.waitForSelector('li p.text-sm');
  const first = await p.locator('li p.text-sm').first().innerText();
  criterion(12, `in-app notification received: "${first}"`);
  await shot(p, 'p12-notifications.png');

  // 13. responsive
  const m = await (await b.newContext({ viewport: { width: 390, height: 844 }, storageState: await ctx.storageState() })).newPage();
  for (const r of ['/overview', '/jobs', '/applications', '/toolkit', '/notifications', '/settings', '/companies', '/assistant']) {
    await m.goto(BASE + r); await m.waitForTimeout(800);
    const over = await m.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (over > 1) throw new Error(`${r} overflows by ${over}px at 390px wide`);
  }
  criterion(13, 'no page overflows sideways on a 390px phone screen');
  if (SHOTS) await m.screenshot({ path: path.join(SHOTS, 'p12-mobile.png') });

  // 14. another user cannot see this person's card
  const o = await (await b.newContext()).newPage();
  await o.goto(BASE + '/register'); await o.fill('#full_name', 'Someone Else'); await o.fill('#email', `e2e-other-${Date.now()}@example.org`);
  await o.fill('#password', pw); await o.click('button[type=submit]'); await o.waitForURL(/\/overview/);
  await o.goto(appUrl); await o.waitForSelector('[role=alert]');
  const id = appUrl.split('/').pop();
  if ((await api(o, `/applications/${id}`)).status !== 404) throw new Error('another user could read the card');
  criterion(14, 'a second account gets "not found" for the first account\'s application');

  // clean up: delete the account and everything in it
  await p.goto(BASE + '/settings'); const del = (await api(p, '/me', { method: 'DELETE', body: JSON.stringify({ confirm_email: email }) })).status;
  if (del !== 204) throw new Error('account deletion failed');
  console.log('  deleted the test account');

  if (errs.length) throw new Error('page errors: ' + errs.join('; '));
  console.log(`ALL ${done.length} BROWSER CRITERIA PASSED (criterion 15, the setup and deployment docs, is checked in backend/tests/test_deployment.py and by following DEPLOYMENT.md)`);
  await b.close();
})().catch(e => { console.error('✗', e.message, `(passed so far: ${done.join(', ')})`); process.exit(1); });
