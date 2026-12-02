// Phase 8 browser check: Potential Employers, the company list and detail with sourced facts, recruiters, admin controls.
// Needs stored jobs. Admin steps run when E2E_ADMIN_EMAIL/E2E_ADMIN_PASSWORD are set.
const path = require('path');
const { chromium } = require('playwright');
const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:3000';
const SHOTS = process.env.E2E_SHOTS;
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  const step = (s) => console.log('✓', s);
  await p.goto(BASE + '/register'); await p.fill('#full_name', 'Abhishek Kumar'); await p.fill('#email', `e2e-co-${Date.now()}@example.org`);
  await p.fill('#password', 'carbon-mrv-2026'); await p.click('button[type=submit]'); await p.waitForURL(/\/overview/); step('registered');

  if (process.env.E2E_ADMIN_EMAIL) {
    const a = await (await b.newContext({ viewport: { width: 1400, height: 900 } })).newPage(); a.on('pageerror', e => errs.push(e.message));
    await a.goto(BASE + '/login'); await a.fill('#email', process.env.E2E_ADMIN_EMAIL); await a.fill('#password', process.env.E2E_ADMIN_PASSWORD);
    await a.click('button[type=submit]'); await a.waitForURL(/\/overview/); await a.goto(BASE + '/admin');
    await a.click('button:has-text("Update company database")'); await a.waitForSelector('text=/jobs linked to companies/');
    await a.waitForSelector('text=Research companies'); step('admin updated the company database');
  }

  await p.goto(BASE + '/companies'); await p.waitForSelector('text=/Upload a CV/'); step('Potential Employers ask for a profile first');
  await p.goto(BASE + '/toolkit/profiles'); await p.click('button:has-text("Add demo profile")'); await p.waitForURL(/profiles\/.+/);
  await p.goto(BASE + '/companies'); await p.waitForSelector('text=Next step:');
  const cards = await p.locator('text=Next step:').count(); const none = await p.locator('text=No open roles now').count();
  step(`Potential Employers: ${cards} organisations, ${none} with no open roles`);
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p8-potential.png'), fullPage: false });

  await p.click('role=tab[name="All organisations"]'); await p.waitForSelector('text=/\\d+ organisations?/');
  console.log('  ', await p.locator('text=/\\d+ organisations?/').innerText());
  await p.fill('[aria-label="Search companies"]', 'Verra'); await p.keyboard.press('Enter');
  await p.waitForSelector('text=/^1 organisation$/'); await p.click('a:has-text("Verra")');
  await p.waitForSelector('text=What we know, and from where'); await p.waitForSelector('text=Not checked');
  if (await p.locator('text=/Verra (is|was) (a|the)/').count()) throw new Error('unsourced description shown');
  step('company page shows the website as not checked, and no unsourced description');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p8-company.png'), fullPage: true });

  await p.goto(BASE + '/recruiters'); await p.waitForSelector('text=/never guesses emails/');
  step('recruiters page explains the public-only rule');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p8-recruiters.png'), fullPage: false });

  const m = await (await b.newContext({ viewport: { width: 390, height: 844 }, storageState: await ctx.storageState() })).newPage();
  for (const u of ['/companies', '/recruiters']) {
    await m.goto(BASE + u); await m.waitForTimeout(1500);
    const overflow = await m.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    if (overflow) { errs.push(`horizontal overflow on ${u}`); }
  }
  console.log('page errors:', errs); await b.close(); if (errs.length) process.exit(1);
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
