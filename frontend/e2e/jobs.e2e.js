// Phase 6 browser check: job search with Boolean queries and filters, sector pages, job detail and admin discovery controls.
// Needs stored jobs (run discovery first, or seed fixtures). Admin steps run when E2E_ADMIN_EMAIL/E2E_ADMIN_PASSWORD are set.
const path = require('path');
const { chromium } = require('playwright');
const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:3000';
const SHOTS = process.env.E2E_SHOTS;
const count = async (p) => Number((await p.locator('p[aria-live=polite]').first().innerText()).match(/\d+/)[0]);
const countChange = async (p, ok) => { for (let i = 0; i < 60; i++) { const t = await p.locator('p[aria-live=polite]').first().innerText().catch(() => '');
  const n = Number((t.match(/^\d+/) ?? [NaN])[0]); if (!t.includes('updating') && ok(n)) return n; await p.waitForTimeout(250); } throw new Error('job count did not change'); };
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  const step = (s) => console.log('✓', s);
  await p.goto(BASE + '/register'); await p.fill('#full_name', 'Abhishek Kumar'); await p.fill('#email', `e2e-jobs-${Date.now()}@example.org`);
  await p.fill('#password', 'carbon-mrv-2026'); await p.click('button[type=submit]'); await p.waitForURL(/\/overview/); step('registered');

  await p.goto(BASE + '/jobs'); await p.waitForSelector('text=/^\\d+ jobs?/');
  const all = await count(p); if (!all) throw new Error('no jobs stored'); step(`jobs page lists ${all} jobs`);
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p6-jobs.png'), fullPage: false });

  await p.fill('[aria-label="Search jobs"]', 'carbon OR climate -intern'); await p.click('button:has-text("Search")');
  const searched = await countChange(p, (n) => n < all); step(`Boolean search narrows to ${searched}`);

  await p.fill('[aria-label="Search jobs"]', 'carbon AND ('); await p.click('button:has-text("Search")');
  await p.waitForSelector('div.text-danger[role=alert]'); console.log('  bad query message:', await p.locator('div.text-danger[role=alert]').innerText()); step('bad query explained');

  await p.fill('[aria-label="Search jobs"]', ''); await p.click('button:has-text("Search")'); await p.waitForSelector('text=/^\\d+ jobs?/');
  await p.check('text=Open to India'); const india = await countChange(p, (n) => n < all);
  step(`India filter: ${india} jobs`);

  await p.goto(BASE + '/jobs/carbon'); await p.waitForSelector('text=/^\\d+ jobs?/'); step(`carbon page: ${await count(p)} jobs`);
  await p.goto(BASE + '/jobs/remote'); await p.waitForSelector('text=/^\\d+ jobs?/'); step(`remote page: ${await count(p)} jobs`);

  await p.locator('a[href^="/jobs/"]').filter({ hasText: /./ }).and(p.locator('a[href*="-"]')).first().click(); await p.waitForSelector('text=Apply on original site');
  await p.waitForSelector('text=Create a profile to see how you match');
  const apply = await p.locator('a:has-text("Apply on original site")').getAttribute('href');
  if (!/^https?:\/\//.test(apply)) throw new Error('apply link is not an external URL');
  await p.waitForSelector('text=Why these labels'); step('job detail shows apply link, label evidence and fit prompt');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p6-job-detail.png'), fullPage: true });

  await p.goto(BASE + '/toolkit/profiles'); await p.click('button:has-text("Add demo profile")'); await p.waitForURL(/profiles\/.+/);
  await p.goBack(); await p.goBack(); await p.waitForSelector('text=Apply on original site'); await p.waitForSelector('text=/You have|Not on your profile|Check|OK/');
  step('fit check runs once a profile exists');
  await p.waitForSelector('text=Match score'); await p.waitForSelector('text=/\\/ 100 for/');
  const score = await p.locator('span.text-3xl').first().innerText(); console.log('  match score:', score);
  await p.click('button:has-text("Check now")'); await p.waitForSelector('text=/checked \\d/');
  console.log('  check result:', (await p.locator('text=Is it still open?').locator('xpath=../..').innerText()).split('\n').slice(1, 4).join(' / '));
  step('match breakdown shown and "Check now" stores a verification');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p7-job-detail.png'), fullPage: true });

  await p.goto(BASE + '/jobs'); await p.waitForSelector('text=/match scores for/');
  await p.selectOption('[aria-label=Sort]', 'match'); await p.waitForTimeout(500);
  await countChange(p, (n) => n > 0);
  const badges = (await p.locator('text=/^Match \\d+$/').allInnerTexts()).map((t) => Number(t.split(' ')[1]));
  if (badges.length < 2 || badges.some((b, i) => i && b > badges[i - 1])) throw new Error('jobs are not sorted by match: ' + badges);
  step(`sorted by match: ${badges.slice(0, 5).join(', ')}…`);
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p7-jobs-match.png'), fullPage: false });

  const m = await (await b.newContext({ viewport: { width: 390, height: 844 }, storageState: await ctx.storageState() })).newPage();
  await m.goto(BASE + '/jobs'); await m.waitForSelector('text=/^\\d+ jobs?/');
  const overflow = await m.evaluate(() => document.documentElement.scrollWidth > window.innerWidth); console.log('  mobile horizontal overflow:', overflow);
  if (SHOTS) await m.screenshot({ path: path.join(SHOTS, 'p6-mobile.png'), fullPage: false });

  if (process.env.E2E_ADMIN_EMAIL) {
    const a = await (await b.newContext({ viewport: { width: 1400, height: 900 } })).newPage(); a.on('pageerror', e => errs.push(e.message));
    await a.goto(BASE + '/login'); await a.fill('#email', process.env.E2E_ADMIN_EMAIL); await a.fill('#password', process.env.E2E_ADMIN_PASSWORD);
    await a.click('button[type=submit]'); await a.waitForURL(/\/overview/);
    await a.goto(BASE + '/admin/sources'); await a.waitForSelector('text=Run discovery on all enabled sources');
    await a.waitForSelector('text=/Last run:/'); await a.waitForSelector('text=Terms:');
    await a.waitForSelector('text=Check if jobs are still open'); await a.click('button:has-text("Link duplicate listings")');
    await a.waitForSelector('text=/Linked \\d+ duplicate/');
    step('admin sees discovery, verification and duplicate controls');
    if (SHOTS) await a.screenshot({ path: path.join(SHOTS, 'p6-admin.png'), fullPage: false });
  }
  console.log('page errors:', errs); await b.close(); if (errs.length || overflow) process.exit(1);
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
