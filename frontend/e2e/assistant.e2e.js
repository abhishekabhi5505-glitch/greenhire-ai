// Phase 5 browser check: the Career Assistant answers from stored jobs with real links, and shows skill gaps.
// Needs labelled fixture jobs (ENVIRONMENT=test) or real jobs. Without an AI key it runs in search mode.
const path = require('path');
const { chromium } = require('playwright');
const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:3000';
const SHOTS = process.env.E2E_SHOTS;
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  const step = (s) => console.log('✓', s);
  const email = `e2e-ai-${Date.now()}@example.org`;
  await p.goto(BASE + '/register'); await p.fill('#full_name', 'Abhishek Kumar'); await p.fill('#email', email);
  await p.fill('#password', 'carbon-mrv-2026'); await p.click('button[type=submit]'); await p.waitForURL(/\/overview/); step('registered');

  await p.goto(BASE + '/assistant'); await p.waitForSelector('text=Try one of these');
  await p.waitForSelector('text=Create a profile first'); step('skill gaps ask for a profile first');
  const mode = (await p.locator('text=/AI on: Claude|Search mode/').first().innerText()); console.log('  mode badge:', mode);

  await p.click('button:has-text("Find remote carbon jobs open to India")');
  const answer = p.locator('[data-role=assistant]').last(); await answer.waitFor();
  const text = await answer.innerText(); console.log('  reply:', text.split('\n').slice(0, 3).join(' / '));
  const links = await answer.locator('a[href^="http"]').evaluateAll(as => as.map(a => a.href));
  if (!links.length) throw new Error('no job links in the answer');
  if (/Carbon Markets Associate/.test(text)) throw new Error('US-only job shown for an India query');
  step(`answer lists ${links.length} job link(s), and the US-only job is left out`);
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p5-assistant.png'), fullPage: true });

  await p.fill('[aria-label=Message]', 'Which job sources are connected?'); await p.keyboard.press('Enter');
  await p.waitForFunction(() => document.querySelectorAll('[data-role=assistant]').length === 2);
  if (!/Connected job sources|source/i.test(await p.locator('[data-role=assistant]').last().innerText())) throw new Error('sources answer missing');
  step('follow-up question answered');

  await p.goto(BASE + '/toolkit/profiles'); await p.click('button:has-text("Add demo profile")'); await p.waitForURL(/profiles\/.+/);
  await p.goto(BASE + '/assistant'); await p.waitForSelector('text=/Based on \\d+ open job/');
  step('skill gaps computed from stored jobs once a profile exists');
  if (SHOTS) await p.screenshot({ path: path.join(SHOTS, 'p5-assistant-gaps.png'), fullPage: true });

  const m = await (await b.newContext({ viewport: { width: 390, height: 844 }, storageState: await ctx.storageState() })).newPage();
  await m.goto(BASE + '/assistant'); await m.waitForSelector('text=Try one of these');
  const overflow = await m.evaluate(() => document.documentElement.scrollWidth > window.innerWidth); console.log('  mobile horizontal overflow:', overflow);
  if (SHOTS) await m.screenshot({ path: path.join(SHOTS, 'p5-mobile.png'), fullPage: true });
  console.log('page errors:', errs); await b.close(); if (errs.length || overflow) process.exit(1);
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
