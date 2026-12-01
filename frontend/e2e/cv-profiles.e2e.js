// Phase 4 browser check: upload a CV, review parsed skills, apply it to a profile, edit, demo profile, delete.
const path = require('path');
const { chromium } = require('playwright');
const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:3000';
const SHOTS = process.env.E2E_SHOTS;
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  const step = (s) => console.log('✓', s);
  const shot = async (name) => { if (SHOTS) await p.screenshot({ path: path.join(SHOTS, name), fullPage: true }); };
  const email = `e2e-cv-${Date.now()}@example.org`, pw = 'carbon-mrv-2026';
  await p.goto(BASE + '/register'); await p.fill('#full_name', 'Abhishek Kumar'); await p.fill('#email', email); await p.fill('#password', pw);
  await p.click('button[type=submit]'); await p.waitForURL(/\/overview/); step('registered');

  await p.goto(BASE + '/toolkit'); await p.waitForSelector('text=AI parsing is');
  if (!(await p.locator('text=never sent to an outside AI service').count())) throw new Error('consent notice missing'); step('consent-off notice shown');
  await p.setInputFiles('[data-testid=cv-file]', path.join(__dirname, 'fixtures/sample-cv.pdf'));
  await p.waitForSelector('text=Parsed with rules'); await p.waitForSelector('text=Skills found'); step('CV uploaded and parsed with rules');
  for (const s of ['MRV', 'KoboToolbox']) if (!(await p.locator(`span:text-is("${s}")`).count())) throw new Error(`skill ${s} missing`);
  step('expected climate skills shown with evidence');
  await shot('p4-cv-review.png');

  await p.click('button:has-text("Apply to profile")'); await p.waitForSelector('text=Applied to');
  await p.click('a:has-text("From sample-cv.pdf")'); await p.waitForURL(/\/toolkit\/profiles\/.+/); await p.waitForSelector('text=Default profile');
  const name = await p.inputValue('#full_name'); if (name !== 'Abhishek Kumar') throw new Error('name not applied: ' + name);
  step('applied to a new default profile');
  await p.fill('#label', 'MRV analyst'); await p.fill('[aria-label="New skill"]', 'Gold Standard'); await p.press('[aria-label="New skill"]', 'Enter');
  await p.click('button:has-text("Save profile")'); await p.waitForSelector('[role=status]:has-text("Saved")');
  await p.reload(); await p.waitForSelector('span:text-is("Gold Standard")');
  if ((await p.inputValue('#label')) !== 'MRV analyst') throw new Error('label not saved'); step('profile edits persist after reload');
  await shot('p4-profile-editor.png');

  await p.goto(BASE + '/toolkit/profiles'); await p.click('button:has-text("Add demo profile")'); await p.waitForURL(/\/toolkit\/profiles\/.+/);
  await p.waitForSelector('text=Demo profile built'); step('demo profile created');
  p.once('dialog', d => d.accept()); await p.click('button:has-text("Delete")'); await p.waitForURL(/\/toolkit\/profiles$/);
  await p.waitForSelector('text=MRV analyst'); if (await p.locator('a span:text-is("Demo")').count()) throw new Error('demo still listed'); step('profile deleted');
  await shot('p4-profiles.png');

  await p.goto(BASE + '/toolkit'); await p.waitForSelector('text=sample-cv.pdf'); p.once('dialog', d => d.accept());
  await p.click('button:has-text("Delete CV")'); await p.waitForSelector('text=No CVs yet'); step('CV deleted');

  const m = await (await b.newContext({ viewport: { width: 390, height: 844 }, storageState: await ctx.storageState() })).newPage();
  await m.goto(BASE + '/toolkit/profiles'); await m.waitForSelector('text=MRV analyst');
  const overflow = await m.evaluate(() => document.documentElement.scrollWidth > window.innerWidth); console.log('  mobile horizontal overflow:', overflow);
  if (SHOTS) await m.screenshot({ path: path.join(SHOTS, 'p4-mobile.png'), fullPage: true });
  console.log('page errors:', errs); await b.close(); if (errs.length || overflow) process.exit(1);
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
