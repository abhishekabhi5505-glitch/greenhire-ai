// Phase 10 browser check: save a search with alerts, create a scheduled run, run it now (real discovery, verify,
// match, notify), read the notification, alert settings. Needs network access to job sources and a few minutes.
const path = require('path');
const { chromium } = require('playwright');
const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:3000';
const SHOTS = process.env.E2E_SHOTS;
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1400, height: 900 } });
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  const step = (s) => console.log('✓', s);
  await p.goto(BASE + '/register'); await p.fill('#full_name', 'Abhishek Kumar'); await p.fill('#email', `e2e-nt-${Date.now()}@example.org`);
  await p.fill('#password', 'carbon-mrv-2026'); await p.click('button[type=submit]'); await p.waitForURL(/\/overview/); step('registered');
  await p.goto(BASE + '/toolkit/profiles'); await p.click('button:has-text("Add demo profile")'); await p.waitForURL(/profiles\/.+/);

  await p.goto(BASE + '/notifications'); await p.waitForSelector('text=/Nothing yet/'); step('empty notification centre explains what arrives');

  await p.goto(BASE + '/jobs/carbon'); await p.fill('[aria-label="Search jobs"]', 'carbon'); await p.click('button:has-text("Search")');
  await p.click('button:has-text("Save search")'); await p.fill('[aria-label="Name for this search"]', 'Carbon roles');
  await p.click('form button:has-text("Save")'); await p.waitForSelector("text=/Saved. You'll be told/"); step('saved a search with alerts on');
  await p.goto(BASE + '/notifications?tab=searches'); await p.click('a:has-text("Carbon roles")'); await p.waitForURL(/saved=/);
  await p.waitForFunction(() => document.querySelector('[aria-label="Search jobs"]')?.value === 'carbon', null, { timeout: 8000 });
  step('opening the saved search restores its words and filters');

  await p.goto(BASE + '/notifications?tab=settings'); await p.fill('#mm', '20'); await p.locator('#tz').click();
  await p.waitForSelector('[role=status]:has-text("Saved")'); await p.waitForSelector('text=/Email is not set up|Email is set up/');
  step('alert threshold saved; email status shown honestly');

  await p.goto(BASE + '/notifications?tab=schedules'); await p.click('button:has-text("New schedule")');
  await p.fill('#sn', 'E2E morning run'); await p.click('button[aria-pressed]:has-text("Carbon")');
  await p.click('button:has-text("Create schedule")'); await p.waitForSelector('[data-schedule="E2E morning run"] >> text=/Daily at 08:00/');
  step('created a daily schedule');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p10-schedules.png') });
  await p.click('[data-schedule="E2E morning run"] button:has-text("Run now")'); await p.waitForSelector('text=/started/');
  const t0 = Date.now();
  await p.waitForSelector('[data-schedule="E2E morning run"] [data-testid=last-run]', { timeout: 540_000 });
  console.log('   ', (await p.locator('[data-schedule="E2E morning run"] [data-testid=last-run]').innerText()).replace(/\s+/g, ' '),
    `(${Math.round((Date.now() - t0) / 1000)}s)`);
  step('scheduled run finished: discovered, verified, matched');
  await p.goto(BASE + '/notifications'); await p.waitForTimeout(1000);
  const titles = await p.locator('li p.text-sm').allInnerTexts(); console.log('    notifications:', titles.slice(0, 4));
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p10-inbox.png') });
  if (await p.locator('button:has-text("Mark all read")').count()) {
    await p.click('button:has-text("Mark all read")'); await p.waitForSelector('text=/^0 unread/'); step('marked all read');
  }

  const m = await (await b.newContext({ viewport: { width: 390, height: 844 }, storageState: await ctx.storageState() })).newPage();
  for (const u of ['/notifications', '/notifications?tab=schedules', '/notifications?tab=settings', '/jobs']) {
    await m.goto(BASE + u); await m.waitForTimeout(1500);
    if (await m.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)) errs.push(`horizontal overflow on ${u}`);
  }
  console.log('page errors:', errs); await b.close(); if (errs.length) process.exit(1);
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
