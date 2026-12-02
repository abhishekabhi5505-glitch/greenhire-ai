// Phase 9 browser check: track a job, drag it across the Kanban board, history and notes, drafts (edit, export),
// CV analyser, ATS check and roadmap. Needs stored jobs.
const path = require('path');
const { chromium } = require('playwright');
const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:3000';
const SHOTS = process.env.E2E_SHOTS;
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1400, height: 900 }, acceptDownloads: true });
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  const step = (s) => console.log('✓', s);
  await p.goto(BASE + '/register'); await p.fill('#full_name', 'Abhishek Kumar'); await p.fill('#email', `e2e-tr-${Date.now()}@example.org`);
  await p.fill('#password', 'carbon-mrv-2026'); await p.click('button[type=submit]'); await p.waitForURL(/\/overview/); step('registered');
  await p.goto(BASE + '/toolkit/profiles'); await p.click('button:has-text("Add demo profile")'); await p.waitForURL(/profiles\/.+/);

  await p.goto(BASE + '/applications'); await p.waitForSelector('text=Nothing tracked yet'); step('empty board explains how to start');

  await p.goto(BASE + '/jobs/carbon');
  const link = p.locator('main a[href^="/jobs/"]').filter({ hasNotText: /^(All|Remote|Carbon|ESG)/ });
  await link.first().waitFor(); const href = await link.evaluateAll(as => as.map(a => a.getAttribute('href')).find(h => /\/jobs\/[0-9a-f-]{36}$/.test(h)));
  await p.goto(BASE + href); await p.click('button:has-text("Track this job")'); await p.waitForSelector('text=Open on your board');
  step('tracked a job from its page');

  await p.goto(BASE + '/applications'); const card = p.locator('section[data-stage=interested] li[data-card]').first(); await card.waitFor();
  const grip = card.locator('button[aria-label^="Drag"]'); const target = p.locator('section[data-stage=applied] ul');
  const g = await grip.boundingBox(), t = await target.boundingBox();
  await p.mouse.move(g.x + g.width / 2, g.y + g.height / 2); await p.mouse.down();
  for (let i = 1; i <= 12; i++) await p.mouse.move(g.x + (t.x + 40 - g.x) * i / 12, g.y + (t.y + 30 - g.y) * i / 12);
  await p.mouse.up();
  await p.locator('section[data-stage=applied] li[data-card]').first().waitFor({ timeout: 8000 });
  await p.waitForSelector('section[data-stage=applied] >> text=/Follow up \\w/'); step('dragged the card to Applied; a follow-up date was set');
  if (SHOTS) { await p.waitForTimeout(600); await p.screenshot({ path: path.join(SHOTS, 'p9-board.png') }); }

  const sel = p.locator('section[data-stage=applied] li[data-card] select').first();
  await sel.selectOption('interview_scheduled'); await p.locator('section[data-stage=interview_scheduled] li[data-card]').first().waitFor();
  step('moved it with the card menu (keyboard and touch friendly)');

  await p.locator('section[data-stage=interview_scheduled] li[data-card] a').first().click(); await p.waitForURL(/applications\/.+/);
  await p.fill('[aria-label="Add a note"]', 'Spoke to the hiring manager'); await p.click('button:has-text("Add")');
  await p.waitForSelector('li >> text=Spoke to the hiring manager'); await p.waitForSelector('text=/Moved from Applied to Interview scheduled/');
  step('history shows stage moves and the note');

  await p.click('button:has-text("Cover letter")'); await p.waitForURL(/toolkit\/drafts\/.+/);
  const text = await p.inputValue('#draft');
  if (!text.startsWith('Dear Hiring Team,') || !text.includes('Abhishek Kumar')) throw new Error('unexpected cover letter: ' + text.slice(0, 200));
  await p.waitForSelector('text=Fill in these placeholders'); step('cover letter drafted from the profile, placeholders listed');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p9-draft.png'), fullPage: true });
  await p.fill('#draft', text.replace('Dear Hiring Team,', 'Dear Priya,')); await p.click('button:has-text("Save changes")'); await p.waitForSelector('text=Saved');
  const [dl] = await Promise.all([p.waitForEvent('download'), p.click('a:has-text("DOCX")')]);
  if (!(await dl.suggestedFilename()).endsWith('.docx')) throw new Error('bad download name'); step(`edited, saved and downloaded ${await dl.suggestedFilename()}`);

  await p.goto(BASE + '/toolkit/cv-check'); await p.waitForSelector('text=/\\d+ of \\d+ fine/');
  await p.locator('select').first().selectOption({ index: 1 }); await p.locator('text=Keyword in the posting').or(p.locator('text=/GreenHire did not recognise/')).first().waitFor();
  step('CV analyser and ATS keyword check');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p9-cv-check.png'), fullPage: true });
  await p.goto(BASE + '/toolkit/roadmap'); await p.waitForSelector('text=/Based on \\d+ open job|already covers|no open jobs/');
  step('roadmap built from stored jobs');

  const m = await (await b.newContext({ viewport: { width: 390, height: 844 }, storageState: await ctx.storageState() })).newPage();
  for (const u of ['/applications', '/toolkit/drafts', '/toolkit/cv-check', '/toolkit/roadmap']) {
    await m.goto(BASE + u); await m.waitForTimeout(1500);
    const wide = await m.evaluate(() => document.documentElement.scrollWidth > window.innerWidth &&
      [...document.querySelectorAll('body *')].filter(e => {
          if (e.getBoundingClientRect().right <= window.innerWidth + 1) return false;
          for (let a = e.parentElement; a; a = a.parentElement) if (['auto', 'scroll', 'hidden'].includes(getComputedStyle(a).overflowX)) return false;
          return true; })
        .map(e => `${e.tagName}.${String(e.className).slice(0, 60)}`).slice(0, 3).join(' | '));
    if (wide !== false) errs.push(`horizontal overflow on ${u}: ${wide}`);
  }
  if (SHOTS) { await m.goto(BASE + '/applications'); await m.waitForTimeout(1000); await m.screenshot({ path: path.join(SHOTS, 'p9-board-mobile.png') }); }
  console.log('page errors:', errs); await b.close(); if (errs.length) process.exit(1);
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
