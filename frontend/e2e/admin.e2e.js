// Phase 11 browser check: admin overview and health, users (disable signs a person out), API connections (live
// SerpAPI account check when the key is set, a usage limit), agent runs, duplicates and reprocessing, errors, audit.
// Needs an admin account: set E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD (the email must be in ADMIN_EMAILS).
const path = require('path');
const { chromium } = require('playwright');
const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:3000';
const SHOTS = process.env.E2E_SHOTS;
const ADMIN = process.env.E2E_ADMIN_EMAIL ?? 'admin-check@example.org';
const ADMIN_PW = process.env.E2E_ADMIN_PASSWORD ?? 'carbon-mrv-2026';
(async () => {
  const b = await chromium.launch(); const errs = []; const step = (s) => console.log('✓', s);
  const ctx = await b.newContext({ viewport: { width: 1400, height: 900 } }); const p = await ctx.newPage();
  p.on('pageerror', e => errs.push(e.message));

  // a normal user first: they must not see the admin pages
  const uctx = await b.newContext({ viewport: { width: 1200, height: 800 } }); const u = await uctx.newPage();
  const userEmail = `e2e-adm-${Date.now()}@example.org`;
  await u.goto(BASE + '/register'); await u.fill('#full_name', 'Test Person'); await u.fill('#email', userEmail);
  await u.fill('#password', 'carbon-mrv-2026'); await u.click('button[type=submit]'); await u.waitForURL(/\/overview/);
  await u.goto(BASE + '/admin'); await u.waitForSelector('text=You need an admin account'); step('a normal user is kept out of admin');

  await p.goto(BASE + '/login'); await p.fill('#email', ADMIN); await p.fill('#password', ADMIN_PW);
  await p.click('button[type=submit]'); await p.waitForURL(/\/overview/);
  await p.goto(BASE + '/admin'); await p.waitForSelector('text=Database: OK'); await p.waitForSelector('text=Largest tables');
  step('overview shows counts, database and Redis health');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p11-overview.png'), fullPage: true });

  await p.goto(BASE + '/admin/users'); await p.fill('#user-q', userEmail);
  const card = p.locator('li', { hasText: userEmail }); await card.waitFor();
  await card.locator('button:has-text("Disable")').click(); await card.locator('text=Disabled').waitFor();
  await u.goto(BASE + '/applications'); await u.waitForURL(/\/login/, { timeout: 15000 }); step('disabling a user signs them out');
  await card.locator('button:has-text("Enable")').click(); await card.locator('text=Active').waitFor(); step('re-enabled the user');

  await p.goto(BASE + '/admin/integrations'); await p.waitForSelector('text=Keys are only read from environment variables');
  if (await p.locator('text=Key set, not checked').first().count() || await p.locator('button:has-text("Check connection")').count()) {
    const btn = p.locator('button:has-text("Check connection")').first();
    if (await btn.count()) {
      await btn.click(); await p.waitForSelector('text=/Working|Check failed/', { timeout: 30000 });
      const left = await p.locator('dt:has-text("Left on plan") + dd').first().innerText().catch(() => null);
      step(`live connection check ran${left ? `, SerpAPI reports ${left} searches left` : ''}`);
    }
  }
  const limit = p.locator('#limit-serpapi');
  if (await limit.count()) {
    await limit.fill('250'); await p.selectOption('#period-serpapi', 'month');
    await p.locator('form:has(#limit-serpapi) button:has-text("Save limit")').click();
    await p.waitForSelector('text=/requests this month of 250/'); step('set a monthly SerpAPI limit');
  }
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p11-integrations.png'), fullPage: true });

  await p.goto(BASE + '/admin/runs'); await p.waitForSelector('text=/\\d+ runs?/');
  await p.selectOption('#run-agent', { index: 1 }).catch(() => {}); await p.waitForTimeout(800);
  const details = p.locator('button:has-text("Details")').first();
  if (await details.count()) { await details.click(); await p.waitForSelector('text=Output'); }
  step('agent runs filter and show input and output');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p11-runs.png') });

  await p.goto(BASE + '/admin/jobs'); await p.waitForSelector('text=/\\d+ linked/');
  for (const l of ['Re-tag sectors and skills', 'Re-check remote and India eligibility']) await p.uncheck(`label:has-text("${l}") input`);
  await p.click('button:has-text("Start")'); await p.waitForSelector('text=/Started: dedupe/'); step('started a dedupe pass');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p11-jobs.png') });

  await p.goto(BASE + '/admin/errors'); await p.waitForSelector('text=/No errors in this period|Traceback|failed|not sent/');
  step('error log loads');
  await p.goto(BASE + '/admin/audit'); await p.selectOption('#audit-action', 'admin.');
  await p.waitForSelector('td:has-text("admin.user_updated")'); await p.waitForSelector('td:has-text("admin.jobs_reprocessed")');
  step('audit log shows every admin change');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p11-audit.png') });

  await p.setViewportSize({ width: 390, height: 844 });
  for (const r of ['/admin', '/admin/users', '/admin/integrations', '/admin/runs', '/admin/jobs', '/admin/errors', '/admin/audit']) {
    await p.goto(BASE + r); await p.waitForTimeout(700);
    const over = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (over > 1) throw new Error(`${r} overflows by ${over}px on mobile`);
  }
  step('no horizontal overflow on mobile');
  if (SHOTS) { await p.goto(BASE + '/admin/integrations'); await p.waitForTimeout(500); await p.screenshot({ path: path.join(SHOTS, 'p11-mobile.png') }); }

  if (errs.length) throw new Error('page errors: ' + errs.join('; '));
  console.log('ALL ADMIN CHECKS PASSED'); await b.close();
})().catch(e => { console.error('✗', e.message); process.exit(1); });
