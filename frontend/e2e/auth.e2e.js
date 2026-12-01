const { chromium } = require('playwright');
const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:3000';
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  const email = `e2e-${Date.now()}@example.org`, pw = 'carbon-mrv-2026';
  const step = (s) => console.log('✓', s);
  await p.goto(BASE + '/overview'); await p.waitForURL(/\/login\?next=%2Foverview/); step('guard redirects to login');
  await p.click('text=Create an account'); await p.waitForURL(/register/);
  await p.fill('#full_name', 'Abhishek Kumar'); await p.fill('#email', email); await p.fill('#password', 'weak');
  await p.click('button[type=submit]'); // browser minlength blocks submit
  await p.fill('#password', pw); await p.click('button[type=submit]');
  await p.waitForURL(/\/overview/); await p.waitForSelector('text=Abhishek Kumar'); step('registered and landed on overview');
  const cookies = await ctx.cookies(); const c = cookies.find(c => c.name === 'gh_session');
  console.log('  cookie httpOnly:', c.httpOnly, 'sameSite:', c.sameSite);
  const jsSees = await p.evaluate(() => document.cookie.includes('gh_session')); console.log('  readable by JS:', jsSees);
  if (await p.locator('aside a[href="/admin"], a:has-text("View registry")').count() !== 0) throw new Error('admin link visible to non-admin'); step('admin link hidden for normal user');
  await p.goto(BASE + '/settings'); await p.waitForSelector('text=CV matching weights');
  await p.locator('#w-technical_skills').fill('35'); await p.waitForSelector('text=Total 110%');
  if (!(await p.locator('button:has-text("Save weights")').isDisabled())) throw new Error('save enabled at 110');
  await p.locator('#w-experience').fill('15'); await p.click('button:has-text("Save weights")'); await p.waitForSelector('text=Weights saved'); step('weights validated and saved');
  await p.click('text=Allow AI processing of my CV'); await p.waitForSelector('text=Consent given'); step('AI consent recorded');
  
  await p.click('button[aria-label="Log out"]'); await p.waitForURL(/\/login/); step('logged out');
  await p.goto(BASE + '/settings'); await p.waitForURL(/\/login/); step('session cleared');
  await p.fill('#email', email); await p.fill('#password', 'wrong-pass-1'); await p.click('button[type=submit]');
  await p.waitForSelector('text=Email or password is incorrect'); step('wrong password shows error');
  await p.fill('#password', pw); await p.click('button[type=submit]'); await p.waitForURL(/\/settings/); step('logged back in and returned to the page it asked for');
  await p.goto(BASE + '/settings'); await p.waitForSelector('text=Delete account');
  const v = await p.locator('#w-technical_skills').inputValue(); console.log('  persisted technical weight:', v);
  await p.fill('#confirm', email); await p.click('button:has-text("Delete my account")'); await p.waitForURL(BASE + '/'); step('account deleted');
  await p.goto(BASE + '/login'); await p.fill('#email', email); await p.fill('#password', pw); await p.click('button[type=submit]');
  await p.waitForSelector('text=Email or password is incorrect'); step('deleted account cannot log in');
  const m = await (await b.newContext({ viewport: { width: 390, height: 844 } })).newPage(); await m.goto(BASE + '/login'); 
  console.log('page errors:', errs); await b.close();
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
